-- Passwords. psql variables: demo_password (public), admin_password (private); bin/demo passes both.
-- pgcrypto's bcrypt ($2a$) is what the application's BCryptPasswordEncoder checks.
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Runs after V31 (which marked the initial admin hash password_change_required = TRUE) and replaces all five
-- passwords with fresh non-initial ones. Since Caddy blocks password changes on the public demo, clear the flag here.
UPDATE sys_user
SET password = crypt(:'demo_password', gen_salt('bf', 10)),
    password_change_required = FALSE,
    password_changed_at = CURRENT_TIMESTAMP AT TIME ZONE 'UTC'
WHERE username IN ('demo', 'demo.lead', 'demo.dev', 'demo.market');

UPDATE sys_user
SET password = crypt(:'admin_password', gen_salt('bf', 10)),
    password_change_required = FALSE,
    password_changed_at = CURRENT_TIMESTAMP AT TIME ZONE 'UTC'
WHERE username = 'admin';

-- An account that is not one of these five would still carry whatever password the product seeded it with.
-- Stop here, so the nightly job keeps the site in maintenance instead of publishing an account nobody reviewed.
DO $$
DECLARE
    strangers TEXT;
BEGIN
    SELECT string_agg(username, ', ')
    INTO strangers
    FROM sys_user
    WHERE deleted = 0
      AND status = 1
      AND username NOT IN ('admin', 'demo', 'demo.lead', 'demo.dev', 'demo.market');
    IF strangers IS NOT NULL THEN
        RAISE EXCEPTION 'accounts the demo does not know: %', strangers;
    END IF;
END $$;
