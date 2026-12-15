# Evaluation log

Only observed results are listed. No inquiry has been sent to any site.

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

One dry run each; nothing typed or sent. All 13 homepages loaded. Run before the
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
