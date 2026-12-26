# Lead Control — fixed working rules

1. Work only through the existing project path first: GitHub -> existing workflow -> existing amoCRM integration.
2. Do not switch to new browser/session/plugin/access paths just because one API request fails, unless the user explicitly asks for that.
3. One technical step -> verify -> short report. Do not launch parallel production runs.
4. A successful workflow is not proof that the feature is fixed. Before saying "исправлено", verify the real generated data for the concrete case.
5. On amoCRM/API errors, do not replace previously valid data with empty values.
6. For closed leads, freeze the verified result after the first successful read and reuse it on future refreshes.
7. For "Закрыто и не реализовано — 5 дней", "Последний комментарий" means the last meaningful record strictly before closed_at.
8. If a read source cannot return the record text, keep that state explicit; do not present a dash as if there was no record.
9. Every authorized interface change includes both the canonical GitHub Pages dashboard and its existing VPS copy at https://195.140.147.51/lead-control/. Use the existing shared release procedure in Alex19011901/t-invest-tg-remot (docs/DASHBOARD_PARITY_RELEASE_RU.md); keep the canonical code and the server mirror in sync.
10. Do not report the task complete from a successful Pages deployment alone. Verify the concrete behavior on both targets and the exact native VPS receipt. If the existing signing key or delivery channel is unavailable, state that server deployment is blocked; do not describe source preparation as installation or ask the owner to switch to the cloud page as a substitute.

