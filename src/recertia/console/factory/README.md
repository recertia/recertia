# Recertia Factory Floor (view-only)

Client of the headless core (ADR-0012). No writes, no 16th node, no Chief-rec utterances into RunState.

Starting camera is fully zoomed out. Instrumentation board is raised so it appears right under the Factory floor title in that view.

## Layout

- Main line: intake → retrieve → plan → fan_out → solve → validate → join → classify_failure → evolve → distill → review → store → reject_draft → record_dead_end → finalize
- Memory and Improvement planes visible
- Back-wall Kanban board (Escalate / Watch / Ok) with failureClass, soakGate, canary

Sample metrics only. This sketch has no click handlers. The runnable client is
[`../factory-floor/`](../factory-floor/).
