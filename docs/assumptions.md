# Assumptions

The assessment left these points open. Each is a choice we made, not something
the hiring team confirmed.

| # | Assumption | Why | How to change it |
|---|---|---|---|
| 1 | The test phone number and email belong to the hiring team. | They were supplied for live test inquiries. | Edit `contact` in `dealerflow.live.json`. |
| 2 | Whoever runs the tool is authorized to send one test inquiry to each URL they enter. | The evaluators choose the sites, so they cannot be listed in advance. | Replace `"*"` in `approved_hosts` with specific hosts. |
| 3 | A visible browser window is acceptable. | In our tests, 16 of 23 sites refused the headless browser; 15 of those loaded in a visible one. | `--no-headed` |
| 4 | Copying one settings file before the first run is setup, not a manual step. | Nothing is needed after entering a URL. It also prevents sending inquiries by accident. | None |
| 5 | The tool may tick a **required** marketing or contact consent box. | Some forms cannot be sent without it. Optional boxes are left or made unticked, and what was ticked is listed under `consents_given`. | Set `accept_required_consent` to `false`. |
| 6 | Sending a form may imply agreeing to its terms. | Many forms say so beside the button. The FORM stage detail notes it. | None |
| 7 | A required contact preference is answered "Email". | It is the least intrusive choice. | None |
| 8 | Any required comment is "Is this vehicle available?". | It is a plain, relevant inquiry. | None |
| 9 | A required ZIP is the one on the vehicle page. If the page shows none or several, the run stops. | The assessment asks for the dealership's ZIP, so it is never guessed. | None |
| 10 | "Confirmed" means new on-page text that acknowledges the inquiry. | A confirmation sent only by email or text cannot be seen, so it is reported as unconfirmed. | None |
| 11 | CAPTCHAs and refusals are reported, not worked around. | The assessment asks for blocked runs to be reported as such. | None |
| 12 | Dealerships in the United States. | ZIP codes and US website conventions. | None |
