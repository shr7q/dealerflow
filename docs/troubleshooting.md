# Troubleshooting log

## 1. Most sites refuse the browser (open)

- **Observed:** 16 of 23 sites returned HTTP 403, 15 of them on the first page.
- **Cause:** not established. Headless mode, the network address and site policy
  are all possible. No blocked site has been retried with different settings.
- **Current behavior:** the run stops with `BLOCKED`.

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
