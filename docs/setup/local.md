# Local development

## Start the stack

Build the images once, then start Django, PostgreSQL and Redis:

=== "just"

    ```bash
    just build
    just up
    just logs  # follow the container
    just down
    ```

=== "Docker Compose"

    ```bash
    docker compose -f docker-compose.local.yml build
    docker compose -f docker-compose.local.yml up
    ```

The app runs at <http://localhost:8000>.

Migrations also load the seed data: VLOPSEs and the DSA and VLOPSE questions (see
[VLOPSE](../apps/vlopse.md) and [Form handler](../apps/form-handler.md)).


=== "just"

    ```bash
    just manage migrate
    ```

=== "Docker Compose"

    ```bash
    docker compose -f docker-compose.local.yml run --rm django python manage.py migrate
    ```

## Users

- **Normal user:** sign up through the site. The verification email is printed to the
  Django container's console; open the link in it to verify the address.
- **Superuser:**

    === "just"

        ```bash
        just manage createsuperuser
        ```

    === "Docker Compose"

        ```bash
        docker compose -f docker-compose.local.yml run --rm django python manage.py createsuperuser
        ```

## Platform data

Migrations only seed an early version of the platforms (VLOPSEs) and their questions,
and no mappings. Load the current ones after `migrate` on a new database, and again
after a fixture changes, in this order:

```bash
just manage load_vlopses
just manage load_questions
just manage load_mappings
```

## Test Configurations

We currently provide two _fake VLOPSE_ (Mastodon and MySpace) that you may use during development.
They're separate from migrated data.
Loading the mappings is done via `manage.py load_mappings Mastodon|MySpace`.
Load the relevant VLOPSEQuestions via `manage.py loaddata mastodon|myspace`
Load a platform-specific question via `manage.py loaddata platform_specific_question`

## Useful URLs (DEBUG only)

| URL                 | What                                                                   |
|---------------------|------------------------------------------------------------------------|
| `/dev/components/`  | Component gallery, see [UI library](../contributing/ui-library.md)     |
| `/api/docs`         | Interactive API docs (staff only), see [REST API](../reference/api.md) |
| `/400/` … `/500/`   | Error pages                                                            |
| `/__debug__/`       | Django Debug Toolbar                                                   |
