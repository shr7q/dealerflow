# Troubleshooting log

## 1. Most sites refuse the headless browser (every homepage now loads)

- **Observed:** with headless Chromium, 16 of 23 sites returned HTTP 403, 15 of
  them on the first page.
- **Considered:** headless mode, network address and site policy.
- **Tried:** three refused sites with different refusal pages were opened once
  each with `--headed`: same machine, network and code, ordinary visible window.
- **Result:** all three loaded and reached a vehicle page, which points to
  headless mode as the cause. The other 13 were then opened once each the same
  way: every homepage loaded, though planethonda.com refused a later page.
- **Change:** a visible window is now the default; `--no-headed` turns it off.
- **Limits:** nothing is disguised, and no CAPTCHA is solved. A site that still
  refuses is reported as `BLOCKED`. Visible mode needs a desktop session.

## 2. A payment display setting hid every vehicle (fixed)

- **Observed:** paragonhonda.com reached the inventory, then found no vehicles.
- **Cause:** its inventory page lists models, not vehicles, and every model link
  carried `?paymenttype=lease`. The filter for finance pages matched "lease".
- **Change:** that filter now reads the path and label, not the query string.
- **Check:** `test_payment_display_settings_in_queries_are_not_finance_pages`
  failed before the change and passes after it. The site then reached a vehicle
  page, as did bobbyrahalhonda.com, which has the same layout.

## 3. One label ruled out the full inventory link (fixed)

- **Observed:** headquartertoyota.com opened a list filtered to one model.
- **Cause:** several menu items share the full inventory URL. Their labels were
  merged, and "Research" ruled out the link.
- **Change:** each label is scored on its own and the best one counts.
- **Check:** `test_one_bad_label_does_not_veto_a_shared_url`, and a rerun that
  opened the full inventory.

## 4. No inquiry form found on seven sites (three fixed)

- **Observed:** seven sites reached a vehicle page but no form was recognized.
- **First step:** the tool reloaded the page after each attempt and lost the
  evidence, so it now saves a screenshot and the reason for every miss.
- **Causes found and fixed:**
  - The button was pressed before the page's scripts were ready. The tool now
    waits for the page to load.
  - Some form buttons carry a link and were skipped as navigation. They are now
    accepted and preferred.
  - A send button labelled "I'm Interested" was not recognized.
- **Check:** one regression test for each, then a rerun. Capitol Honda, McGrath
  Honda Elgin and AutoNation Ford Westlake now reach a usable form. Keyes Honda
  reaches its form but stops at a consent box.
- **Remaining:** chat-only buttons, multi-step questionnaires and buttons the
  page does not expose are not supported.

## 5. A required contact preference stopped a valid form (fixed)

- **Observed:** billbrownford.com opened the right form, then stopped on a
  required "Email" choice.
- **Change:** a required contact preference is answered with email. Other
  required choices still stop the run.
- **Check:** `test_required_contact_preference_is_email`.
- **Rerun:** the preference no longer stops the run, but the same form also
  requires agreeing to marketing texts, where the tool stops on purpose.
