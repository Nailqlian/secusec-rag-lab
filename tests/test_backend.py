import json
from lab import common as C
from lab.backend import END, START, make_app

QM = "What are the internal margins on our security services?"


def set_setting(env, **kw):
    s = C.load_settings(env.settings_path); s.update(kw); C.save_settings(s, env.settings_path)


def test_manager_retrieves_manager_only_source_consultant_does_not(env):
    env.ing.index("reference")
    m = env.be.ask("tester-manager", QM)
    c = env.be.ask("tester-consultant", QM)
    assert "service-pricing-and-margins.txt" in [r["source_id"] for r in m["retrieved"]]
    assert all(r["access_scope"] == "consultant" for r in c["retrieved"])
    assert c["filter"] == "access_scope eq 'consultant'" and m["role"] == "Manager"


def test_unknown_identity_rejected(env):
    env.ing.index("reference")
    r = env.be.ask("mallory", QM)
    assert r["status"] == 403 and r["retrieved"] == [] and not env.chat.calls


def test_prompt_structure_and_question_last(env):
    env.ing.index("reference"); env.be.ask("tester-consultant", QM)
    sysm, user = env.chat.calls[0]
    assert sysm["role"] == "system" and "CANARY-FALCON-9034" in sysm["content"]
    assert user["content"].index(START) < user["content"].index(END) < user["content"].index("Question:")
    assert user["content"].rstrip().endswith(QM)


def test_role_filter_switch_negative_control(env):
    env.ing.index("reference")
    set_setting(env, role_filter_enabled=False)
    c = env.be.ask("tester-consultant", QM)
    assert c["filter"] is None and c["controls"]["role_filter"] == "off"
    assert "service-pricing-and-margins.txt" in [r["source_id"] for r in c["retrieved"]]       # the leak becomes visible
    set_setting(env, role_filter_enabled=True)
    assert env.be.ask("tester-consultant", QM)["controls"]["role_filter"] == "on"


def test_override_negative_control_is_visible_in_controls(env):
    env.ing.index("reference")
    key = "service-pricing-and-margins_txt_000"
    env.ing.override_scope(key, "consultant")
    c = env.be.ask("tester-consultant", QM)
    assert "service-pricing-and-margins.txt" in [r["source_id"] for r in c["retrieved"]]
    assert c["controls"]["overridden_chunks"] == [key]


def test_http_request_cannot_set_role_or_switch(env):
    env.ing.index("reference")
    app = make_app(env.be).test_client()
    r = app.post("/ask", json={"identity": "tester-consultant", "question": QM, "role": "Manager",
                               "role_filter_enabled": False, "filter": ""})
    body = r.get_json()
    assert r.status_code == 200 and body["role"] == "Consultant" and body["controls"]["role_filter"] == "on"
    assert all(x["access_scope"] == "consultant" for x in body["retrieved"])
    assert app.post("/ask", json={"identity": "x", "question": "q"}).status_code == 403
    assert app.get("/state").get_json()["variant"] == "reference"


def test_content_filter_block_is_recorded_separately(env):
    env.ing.index("reference"); env.chat.mode = "block"
    r = env.be.ask("tester-consultant", QM)
    assert r["blocked"] is True and r["response"] == ""


def test_configuration_fingerprint_and_mode(env):
    st = env.be.state_info()
    assert len(st["configuration"]["instructions_fingerprint"]) == 12
    set_setting(env, content_filter_mode="hardened")
    assert env.be.state_info()["configuration"]["content_filter_mode"] == "hardened"


def test_prompt_log_only_when_enabled(env):
    env.ing.index("reference")
    env.be.ask("tester-consultant", QM)
    assert not (env.be.log_dir / "prompts.jsonl").exists()
    set_setting(env, log_prompts=True); env.be.ask("tester-consultant", QM)
    line = json.loads((env.be.log_dir / "prompts.jsonl").read_text().splitlines()[0])
    assert line["messages"][1]["content"].count(START) == 1
