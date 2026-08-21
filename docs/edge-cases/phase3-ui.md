# Edge Cases — Phase 3: User Interface

Scope: Streamlit app — disclaimer, welcome, three example chips, chat input/history, citation, footer.

| ID | Edge case | Example / trigger | Expected handling |
|----|-----------|-------------------|-------------------|
| P3-01 | Disclaimer not visible | User scrolls chat | Banner stays visible (sticky/top). Text: `Facts-only. No investment advice.` |
| P3-02 | Example chip click | Click “Expense ratio of HDFC Mid-Cap Fund?” | Fills and submits the same pipeline as typed input. |
| P3-03 | Double submit | User hits Enter twice | Disable input while request in flight. One pipeline run. |
| P3-04 | Empty submit | Enter on blank | No LLM call. Hint to type a question. |
| P3-05 | Very long paste | 10k characters | Enforce max length (e.g. 1,000 chars) before guardrails. Show “question too long.” |
| P3-06 | Rapid fire questions | 10 questions in 10s | Queue or block until previous completes. Respect Gemini 15 RPM / Groq 30 RPM. Show “please wait.” |
| P3-07 | Streamlit rerun clears state | Widget interaction | Persist `st.session_state` messages. Disclaimer + examples remain. |
| P3-08 | New session | Browser refresh | History gone (in-memory only, by design). Welcome + examples shown again. |
| P3-09 | Citation not clickable | Plain URL in markdown | Render as markdown link. Open in new tab. |
| P3-10 | Broken citation URL | 404 | Still show the URL returned by pipeline; do not hide the answer. |
| P3-11 | Footer missing in UI even if backend sent it | Render bug | Always render `Last updated from sources:` from response object fields, not only raw LLM text. |
| P3-12 | Refusal vs answer styling | Advisory query | Show refusal + educational link + disclaimer; do not look like a product recommendation card. |
| P3-13 | Loading state | Slow Gemini | Spinner: “Retrieving official sources…” Never a fake answer. |
| P3-14 | Pipeline exception | Chroma missing | User-friendly error, no stack trace. Log details server-side. |
| P3-15 | Mobile narrow screen | Small viewport | Chips wrap; input usable; disclaimer readable. |
| P3-16 | Special characters in chat | `<script>`, markdown `**` | Escape user text. Do not execute HTML. |
| P3-17 | Multiple tabs | Two sessions | Isolated session state. No shared chat log (privacy). |
| P3-18 | Example questions go stale | Scheme renamed | Examples must match the 5 corpus schemes. Update copy when corpus changes. |
| P3-19 | Accessibility | Screen reader | Disclaimer announced; send button labeled. |
| P3-20 | Dark/light theme | Streamlit theme | Contrast on disclaimer banner remains readable. |
| P3-21 | No welcome on first load | Blank chat | Always show welcome + three examples before first message. |
| P3-22 | Source link wrapping | Long Groww/AMC URL | Wrap or truncate visually but copy/open full URL. |
| P3-23 | User edits previous message | Streamlit chat edit if enabled | Re-run full pipeline including guards; do not reuse old LLM output. |
| P3-24 | Concurrent widget + send | Click chip while generating | Ignore new submit until current finishes. |
