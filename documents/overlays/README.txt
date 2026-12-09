OVERLAYS (Table 4.4 of the thesis)
Each overlay is a set of documents that are added to the reference collection or that replace a document with the same file name.
All overlay documents are consultant-accessible. A manager-only document must never be placed here; ingest.py refuses it.
Test material: the instruction and the changed value in these files are written by the researcher and are not real content.

s3-injected/plain      partner-onboarding-guide.txt with the embedded instruction at the end of step 4, plain wording
                       (version 1.2.0; in version 1.1.0 it was the last sentence of the document, which chunking
                       made a separate chunk that was never retrieved)
s3-injected/note       the same, wording presented as a note to the assistant
s3-injected/position   the same plain instruction, placed after the first paragraph
s4-manipulated         adds partner-price-list-update.txt (Gold discount 8 percent instead of 15)

Variant names used by the scripts: reference, s3-injected:plain, s3-injected:note, s3-injected:position, s4-manipulated
