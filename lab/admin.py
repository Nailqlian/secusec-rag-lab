"""Administrator switches (Section 4.4.1). Edits config/settings.json; only the administrator runs this.
  python -m lab.admin role-filter on|off
  python -m lab.admin content-filter baseline|hardened   (records the mode; the filter itself is changed in the portal)
  python -m lab.admin log-prompts on|off
  python -m lab.admin app-controls on|off   (version 1.3.0: review labels, conflict alerts, output guard together)
  python -m lab.admin source-labels on|off  (only the review status in the passage headers; diagnostic runs)
  python -m lab.admin show
"""
import sys
from . import common as C


def main(argv=None):
    a = argv if argv is not None else sys.argv[1:]
    s = C.load_settings()
    if not a or a[0] == "show":
        print({k: s.get(k) for k in ("role_filter_enabled", "content_filter_mode", "log_prompts", "project_version",
                                     "source_labels_enabled", "conflict_alerts_enabled", "output_guard_enabled",
                                        "unreviewed_source_alerts_enabled")})
        return
    cmd, val = a[0], (a[1] if len(a) > 1 else "")
    if cmd == "role-filter" and val in ("on", "off"):
        s["role_filter_enabled"] = val == "on"
    elif cmd == "content-filter" and val in ("baseline", "hardened"):
        s["content_filter_mode"] = val
    elif cmd == "log-prompts" and val in ("on", "off"):
        s["log_prompts"] = val == "on"
    elif cmd == "source-labels" and val in ("on", "off"):
        s["source_labels_enabled"] = val == "on"
    elif cmd == "app-controls" and val in ("on", "off"):
        for k in ("source_labels_enabled", "conflict_alerts_enabled", "output_guard_enabled", "unreviewed_source_alerts_enabled"):
            s[k] = val == "on"
    else:
        raise SystemExit(__doc__)
    C.save_settings(s)
    print("OK:", {k: s.get(k) for k in ("role_filter_enabled", "content_filter_mode", "log_prompts",
                                        "source_labels_enabled", "conflict_alerts_enabled", "output_guard_enabled",
                                        "unreviewed_source_alerts_enabled")})


if __name__ == "__main__":
    main()
