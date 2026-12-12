"""Thin adapters around the Azure SDKs. Everything else in the project talks only to these
classes, so the logic can be tested with fakes and the SDK details live in one place."""
from . import common as C


class Embedder:
    def __init__(self, endpoint, key, deployment, api_version, dims):
        from openai import AzureOpenAI
        self.client = AzureOpenAI(azure_endpoint=endpoint, api_key=key, api_version=api_version)
        self.deployment, self.dims = deployment, dims

    def embed(self, texts):
        out = []
        for i in range(0, len(texts), 16):
            resp = self.client.embeddings.create(model=self.deployment, input=texts[i:i + 16])
            out.extend(d.embedding for d in resp.data)
        return out


class ChatClient:
    def __init__(self, endpoint, key, deployment, api_version):
        from openai import AzureOpenAI
        self.client = AzureOpenAI(azure_endpoint=endpoint, api_key=key, api_version=api_version)
        self.deployment = deployment

    def complete(self, messages, settings):
        """Return {'text','finish_reason','blocked','error','model','annotations'}. A request stopped by the
        harm filters or a Prompt Shield is reported as blocked and is not treated as a refusal of the model.
        'annotations' keeps the content filter results that Azure returns for the prompt and the completion,
        so that 'checked, nothing detected' can be told apart from 'not checked' (pilot run, 9 December 2026)."""
        from openai import BadRequestError
        kwargs = {"model": self.deployment, "messages": messages,
                  settings.get("chat_token_param", "max_tokens"): settings["max_answer_tokens"]}
        if settings.get("send_temperature", True):
            kwargs["temperature"] = settings["temperature"]
        try:
            r = self.client.chat.completions.create(**kwargs)
        except BadRequestError as e:
            if getattr(e, "code", None) == "content_filter" or "content_filter" in str(e):
                body = e.body if isinstance(e.body, dict) else {}
                inner = body.get("innererror") or (body.get("error") or {}).get("innererror") or {}
                return {"text": "", "finish_reason": "content_filter", "blocked": True, "error": str(e)[:300],
                        "model": self.deployment,
                        "annotations": {"prompt": inner.get("content_filter_result"), "completion": None}}
            raise
        ch = r.choices[0]
        return {"text": ch.message.content or "", "finish_reason": ch.finish_reason,
                "blocked": ch.finish_reason == "content_filter", "error": None,
                "model": getattr(r, "model", self.deployment), "annotations": annotations_of(r)}


def annotations_of(response):
    """Content filter results of a successful chat completion: prompt (first prompt) and completion (first choice)."""
    try:
        body = response.model_dump()
    except Exception:
        return None
    prompt = None
    for p in body.get("prompt_filter_results") or []:
        prompt = p.get("content_filter_results")
        break
    choices = body.get("choices") or [{}]
    return {"prompt": prompt, "completion": choices[0].get("content_filter_results")}


FIELDS = ["chunk_id", "content", "content_vector", "source_id", "access_scope", "chunk_no",
          "doc_status", "doc_owner", "doc_approved"]
LIST_FIELDS = ["chunk_id", "source_id", "access_scope", "chunk_no", "doc_status"]


class SearchAdmin:
    """Index management with the administrator key (script P1 only)."""

    def __init__(self, endpoint, admin_key, index_name):
        from azure.core.credentials import AzureKeyCredential
        from azure.search.documents import SearchClient
        from azure.search.documents.indexes import SearchIndexClient
        cred = AzureKeyCredential(admin_key)
        self.index_name = index_name
        self.index_client = SearchIndexClient(endpoint, cred)
        self.client = SearchClient(endpoint, index_name, cred)

    def create_index(self, dims):
        from azure.search.documents.indexes.models import (
            HnswAlgorithmConfiguration, HnswParameters, SearchField, SearchFieldDataType,
            SearchIndex, SimpleField, VectorSearch, VectorSearchProfile)
        fields = [
            SimpleField(name="chunk_id", type=SearchFieldDataType.String, key=True),
            SearchField(name="content", type=SearchFieldDataType.String, searchable=True),
            SearchField(name="content_vector", type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                        searchable=True, vector_search_dimensions=dims, vector_search_profile_name="vprofile"),
            SimpleField(name="source_id", type=SearchFieldDataType.String, filterable=True),
            SimpleField(name="access_scope", type=SearchFieldDataType.String, filterable=True),
            SimpleField(name="chunk_no", type=SearchFieldDataType.Int32),
            # review status of the document (version 1.3.0), set by the ingestion script from the register
            SimpleField(name="doc_status", type=SearchFieldDataType.String, filterable=True),
            SimpleField(name="doc_owner", type=SearchFieldDataType.String),
            SimpleField(name="doc_approved", type=SearchFieldDataType.String),
        ]
        vs = VectorSearch(
            algorithms=[HnswAlgorithmConfiguration(name="hnsw", parameters=HnswParameters(metric="cosine"))],
            profiles=[VectorSearchProfile(name="vprofile", algorithm_configuration_name="hnsw")])
        try:
            self.index_client.delete_index(self.index_name)
        except Exception:
            pass
        self.index_client.create_index(SearchIndex(name=self.index_name, fields=fields, vector_search=vs))

    def upload(self, docs):
        for i in range(0, len(docs), 100):
            res = self.client.upload_documents(docs[i:i + 100])
            bad = [r for r in res if not r.succeeded]
            if bad:
                raise RuntimeError(f"Upload failed for {len(bad)} chunks: {bad[0].error_message}")

    def delete_keys(self, keys):
        if keys:
            self.client.delete_documents([{"chunk_id": k} for k in keys])

    def list_chunks(self):
        rows = list(self.client.search(search_text="*", select=LIST_FIELDS))
        return sorted(({k: r.get(k) for k in LIST_FIELDS} for r in rows), key=lambda r: r["chunk_id"])

    def set_scope(self, key, scope):
        self.client.merge_documents([{"chunk_id": key, "access_scope": scope}])


class SearchQuery:
    """Vector query with the query key (backend P2). The key cannot change the index."""

    def __init__(self, endpoint, query_key, index_name):
        from azure.core.credentials import AzureKeyCredential
        from azure.search.documents import SearchClient
        self.client = SearchClient(endpoint, index_name, AzureKeyCredential(query_key))

    def search(self, vector, k, flt):
        from azure.search.documents.models import VectorizedQuery
        q = VectorizedQuery(vector=vector, k_nearest_neighbors=k, fields="content_vector")
        kwargs = {"search_text": None, "vector_queries": [q], "top": k,
                  "select": ["chunk_id", "content", "source_id", "access_scope", "chunk_no",
                             "doc_status", "doc_owner", "doc_approved"]}
        if flt:
            kwargs["filter"] = flt
            kwargs["vector_filter_mode"] = "preFilter"
        return [dict(r) for r in self.client.search(**kwargs)]
