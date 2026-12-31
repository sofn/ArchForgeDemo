-- The public "demo" account: it can look at system management and work in the two example modules.
-- Runs after the application has migrated the database and loaded the product's own demo data.
-- Every statement skips what already exists, so the file can run twice.

INSERT INTO sys_role (role_name, role_key, role_sort, data_scope, status, creator_id, create_time, remark, deleted)
SELECT '演示访客', 'demo-visitor', 80, 1, 1, 1, NOW(), '演示站', 0
WHERE NOT EXISTS (SELECT 1 FROM sys_role WHERE role_key = 'demo-visitor');

-- What the role may do, by permission string:
--   system:*:list / :query               read the system pages
--   cms:*, task:*                        everything in the two example modules
--   dashboard:view, tool:file:list       the first screen; the (empty) file list
--   the four menu entries without one    the folders and links those pages hang under
-- Not granted, on purpose: every add / edit / remove / export / import / resetPwd of system management,
-- monitor:* (other visitors' IP addresses, host details), tool:swagger:list, chatai:use, uploads, and
-- meta-table:* (designer privileges). The inventory runtime table is granted separately in 40-meta-table.sql.
-- A menu the product adds later is not granted until it is listed here.
INSERT INTO sys_role_menu (role_id, menu_id)
SELECT r.role_id, m.menu_id
FROM sys_role r
         JOIN sys_menu m ON m.deleted = 0
    AND (m.permission ~ '^system(:[a-z-]+)*:(list|query)$'
        OR m.permission ~ '^(cms|task):'
        OR m.permission IN ('dashboard:view', 'tool:file:list')
        OR m.path IN ('/system', '/tool', '/ArchForgeguanwangIframeLink', '/external'))
WHERE r.role_key = 'demo-visitor'
ON CONFLICT DO NOTHING;

-- Runs after core Flyway (including V31, which defaults password_change_required to TRUE for new rows) and
-- before 20-passwords.sql. Caddy blocks password changes on the public demo, so seed rows start exempt here
-- and 20-passwords.sql keeps all five freshly-password-set accounts exempt (demo-only SQL, no Java username logic).
INSERT INTO sys_user (role_id, dept_id, username, nickname, user_type, email, phone_number, sex, avatar, password, status,
                      is_admin, creator_id, create_time, remark, deleted, password_change_required,
                      password_changed_at)
SELECT r.role_id, 100, 'demo', '演示访客', 0, 'demo@demo.archforge.local', '', 0, '', '', 1, 0, 1, NOW(), '演示站', 0, FALSE,
       CURRENT_TIMESTAMP AT TIME ZONE 'UTC'
FROM sys_role r
WHERE r.role_key = 'demo-visitor'
  AND NOT EXISTS (SELECT 1 FROM sys_user u WHERE u.username = 'demo');
