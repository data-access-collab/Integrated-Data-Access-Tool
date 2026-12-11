# Core

`idat.core` holds code shared by the other apps.

| Module                              | What                                                                                 |
|-------------------------------------|--------------------------------------------------------------------------------------|
| `templatetags/idat_base_tags.py`    | `define` and `get_icon` tags; registered as template builtins                        |
| `forms.py`                          | Shared form helpers, e.g. `country_choices()` for `<c-country-select>`               |
| `forms/widgets.py`                  | Shared widgets, e.g. `TileRadioSelect` (a question as tiles, `<c-tile-radio-group>`) |
| `views/dev_gallery.py`              | Component gallery at `/dev/components/` (DEBUG only)                                 |
| `api/schema.py`                     | Shared API schemas, e.g. `ActionOut`                                                 |
| `audit.py`                          | Audit log helpers (see below)                                                        |
| `checks.py`                         | System checks that keep the audit settings in sync with the models                   |

Templates, cotton components and icons live in `idat/templates/`; see the
[UI library](../contributing/ui-library.md).

## Audit log

[django-auditlog](https://django-auditlog.readthedocs.io/) records who created,
changed or deleted what. Entries are in the admin under *Auditlog*.

- **Changes:** only models listed in `AUDITLOG_INCLUDE_TRACKING_MODELS`
  (`config/settings/base.py`) are logged, with field exclusions and masks per
  model. The actor and a correlation id come from `AuditlogMiddleware`; IP
  addresses are not stored.
- **Access:** opening an object someone else owns writes an `access` entry
  (`audit.log_foreign_access`), e.g. a superuser viewing another user's project.

### Reading an object's history

The *Auditlog* admin lists all entries and can filter them by model. An admin view
that adds `IdatAuditlogMixin` (`audit.py`) also gets an *Audit log* column and an
*Audit log* button next to *History* on the change form. Both open one object's
entries, newest first, with a *Download CSV* link (one row per changed field).
`auditlog_field_filters` adds links/filters that keep only the entries that
changed certain fields, e.g. on `AccessCaseAdmin`:

```python
auditlog_field_filters = {
    "sharing": ("Only sharing settings", AccessCase.SHARING_FIELDS)
}
```

This differs from the admin's own *History* button, which only shows edits made in the
admin. With `OwnerAccessLogMixin`, opening someone else's object history is logged as
access too.

### Wiring up

- **A new model:** add it to `AUDITLOG_INCLUDE_TRACKING_MODELS`, excluding or
  masking sensitive fields (`{"model": …, "exclude_fields": […]}`), or to
  `AUDITLOG_UNTRACKED_MODELS` if it should not be audited.
- **A view showing someone else's objects:** call
  `log_foreign_access(request, obj, owner_lookup)` where the object is fetched
  (as `ProjectOwnerRequiredMixin.get_object` does).
- **An admin showing them:** add `OwnerAccessLogMixin` and set `owner_lookup` to
  the path to the owner, e.g. `"access_case__project__owner"`.

The system checks (`idat.A001`–`A004`, run by `migrate` and `runserver`) fail on
unlisted models, unknown model or field names and invalid `owner_lookup`s. Whether a
new field is sensitive is up to review.
