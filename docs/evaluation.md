# Evaluation log

Only observed results are listed. Live inquiries were sent only on 2026-12-15 (last
section). Before that, no inquiry form was filled in or sent on a real site, though
two dry runs did trigger a chat message; see the correction below.

## 2026-12-14: view-only discovery (Phase 2)

Headless Chromium, no forms filled in or sent. Sites were picked by hand.

| Site | Furthest point | Outcome |
|---|---|---|
| longotoyota.com | Vehicle page | Found |
| ricart.com | Vehicle page | Found |
| headquartertoyota.com | Vehicle page | Found |
| earnhardtford.com | Vehicle page | Found |
| paragonhonda.com | Vehicle page | Found |
| bobbyrahalhonda.com | Vehicle page | Found |
| mcgrathhonda.com | Homepage | `INVENTORY_NOT_FOUND`: page only links to two sister stores |
| toyotaofnaperville.com | Homepage | `BLOCKED`: inventory host returned 403 |
| 15 others, below | None | `BLOCKED`: homepage returned 403 |

Refused at the homepage: galpinford, schaumburgtoyota, normreeveshondacerritos,
sewellford, billbrownford, davesmith, mcgrathhondaelgin, kendalltoyota,
germaintoyotaofcolumbus, autonationfordwestlake, planethonda, jimellischevrolet,
herbchambers, keyeshonda, capitolhonda (all .com).

Totals: 23 dealership sites, 6 reached a vehicle page, 16 blocked, 1 had no
inventory of its own. Five more addresses were excluded because they did not
resolve or were parked domains.

The six successes cover only two website layouts, so they say little about others.

## 2026-12-14: visible browser (after Phase 2)

Three sites refused above were opened once each with `--headed`, view-only.

| Site | Headless | Visible window |
|---|---|---|
| schaumburgtoyota.com | 403 | Vehicle page |
| sewellford.com | 403 | Vehicle page |
| galpinford.com | 403 | Vehicle page |

## 2026-12-14: form inspection (Phase 3)

Dry runs in a visible window. Buttons that open a form were pressed; nothing was
typed or sent. All six ended with `DRY_RUN_COMPLETE`.

| Site | Opened with | Form needs a ZIP |
|---|---|---|
| longotoyota.com | Confirm Availability | Yes, found |
| ricart.com | I'm Interested (Confirm Availability showed no form) | No |
| headquartertoyota.com | Request Best Price | No |
| earnhardtford.com | Confirm Availability | No |
| paragonhonda.com | Ask a Question | Yes, found |
| bobbyrahalhonda.com | Confirm Availability | Yes, found |

## 2026-12-14: the 13 other refused sites (visible browser)

One dry run each; no form filled in or sent. All 13 homepages loaded. Run before the
Phase 4 changes, and not repeated since.

| Site | Furthest point | Outcome |
|---|---|---|
| normreeveshondacerritos.com | Form | `DRY_RUN_COMPLETE` (Check Availability) |
| germaintoyotaofcolumbus.com | Form | `DRY_RUN_COMPLETE` (Message Us) |
| jimellischevrolet.com | Form | `DRY_RUN_COMPLETE` (Message Us) |
| billbrownford.com | Form | `VALIDATION_FAILED`: required contact preference |
| davesmith.com | Vehicle page | `FORM_NOT_FOUND` |
| mcgrathhondaelgin.com | Vehicle page | `FORM_NOT_FOUND` |
| kendalltoyota.com | Vehicle page | `FORM_NOT_FOUND` |
| autonationfordwestlake.com | Vehicle page | `FORM_NOT_FOUND` |
| herbchambers.com | Vehicle page | `FORM_NOT_FOUND` |
| keyeshonda.com | Vehicle page | `FORM_NOT_FOUND` |
| capitolhonda.com | Vehicle page | `FORM_NOT_FOUND` |
| toyotaofnaperville.com | Inventory | `VEHICLE_NOT_FOUND`: lists models, not vehicles |
| planethonda.com | Inventory | `BLOCKED`: vehicle stage returned 403 |

### Correction: chat buttons

On davesmith.com, "Ask a Question" is a chat button. Pressing it sent a canned
message ("Connect me with sales regarding this vehicle") with no contact details.
This happened in two dry runs. On keyeshonda.com, "Confirm Availability" opened a
chat window and may have started a session in three visits. Question buttons now
rank lower and buttons that name a form rank higher, which reduces this risk but
does not remove it.

## 2026-12-14: repeat visits (Phase 5)

At most three more visits per site, with no form filled in or sent.
planethonda.com was not retried because it refused the visible browser too.

| Site | Latest result | Reason |
|---|---|---|
| schaumburgtoyota.com | `DRY_RUN_COMPLETE` | |
| sewellford.com | `DRY_RUN_COMPLETE` | |
| galpinford.com | `DRY_RUN_COMPLETE` | |
| capitolhonda.com | `DRY_RUN_COMPLETE` | Fixed: send button says "I'm Interested" |
| mcgrathhondaelgin.com | `DRY_RUN_COMPLETE` | Fixed: button was pressed too early |
| autonationfordwestlake.com | `DRY_RUN_COMPLETE` | Fixed: form button carries a link |
| keyeshonda.com | `VALIDATION_FAILED` | Form found; consent box looks required, not certain |
| billbrownford.com | `VALIDATION_FAILED` | Form requires agreeing to marketing texts |
| davesmith.com | `FORM_NOT_FOUND` | Button opens a chat; not visited again |
| herbchambers.com | `FORM_NOT_FOUND` | Multi-step questionnaire from another company |
| kendalltoyota.com | `FORM_NOT_FOUND` | Visible button not reachable as a page button |
| toyotaofnaperville.com | `VEHICLE_NOT_FOUND` | Model buttons carry no links |

### Where the 23 sites stand

15 reach a usable form: the 6 from Phase 3, 3 of the 13 refused sites on their
first visible visit, and the 6 above. These sites were used to develop the tool,
so this is not an estimate for unseen sites, and no receipt has been tested live.

## 2026-12-14: 10 unseen sites

Version `8a112b2`, one dry run each. The addresses were listed before any was
opened, and the code was not changed during or after the run. Nothing was typed
or sent.

| Site | Outcome |
|---|---|
| tustintoyota.com | `DRY_RUN_COMPLETE` |
| nissanofbowie.com | `DRY_RUN_COMPLETE` |
| hyundaiofelpaso.com | `DRY_RUN_COMPLETE` |
| courtesychev.com | `DRY_RUN_COMPLETE` |
| subaruofportland.com | `DRY_RUN_COMPLETE` |
| jimclicknissan.com | `DRY_RUN_COMPLETE` |
| mikecalverttoyota.com | `DRY_RUN_COMPLETE` |
| hondaofsantamonica.com | `BLOCKED`: inventory page returned 403 |
| peoriaford.com | `FORM_NOT_FOUND`: inquiry button leads to a separate checkout site |
| sandersonford.com | `FORM_NOT_FOUND`: no recognized inquiry button |

7 of 10 reached a usable form. This does not measure confirmed submissions.

## 2026-12-15: 10 live inquiries

Visible browser, the assessment's test contact, at most one inquiry per site. Sites
were chosen because an earlier dry run had reached a form, so this is not an
estimate for unseen sites.

| Site | Outcome | Notes |
|---|---|---|
| nissanofbowie.com | `CONFIRMED` | |
| hyundaiofelpaso.com | `CONFIRMED` | Second run; the first could not connect |
| courtesychev.com | `CONFIRMED` | |
| sewellford.com | `CONFIRMED` | |
| galpinford.com | `SUBMITTED_UNCONFIRMED` | Opened a payment calculator; no acknowledgement |
| tustintoyota.com | `SUBMITTED_UNCONFIRMED` | Page showed a reCAPTCHA error; now reported as `BLOCKED` |
| subaruofportland.com | `CONFIRMED` | Second run; in the first, a promotion covered submit |
| jimclicknissan.com | `CONFIRMED` | |
| mikecalverttoyota.com | `CONFIRMED` | |
| capitolhonda.com | `BLOCKED` | reCAPTCHA error after submit |

**7 of 10 confirmed.** Submit was pressed once on each site. Two sites were run
twice, and only because the first run ended before submit was pressed. No inquiry
was resent to the three sites that did not confirm.

The code changed during the session: a `www.` fallback after Nissan of Bowie, the
CAPTCHA label after Tustin Toyota, and covered submit buttons after Subaru of
Portland's first run. See entries 6 to 8 in [troubleshooting.md](troubleshooting.md).
