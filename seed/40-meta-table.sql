-- Register one visible runtime menu with CRUD permissions (list/add/edit/remove); no designer, import/export
-- or other-table grants.
INSERT INTO sys_menu (menu_name, menu_type, router_name, parent_id, path, is_button, permission, meta_info,
                      status, creator_id, create_time, deleted)
SELECT '演示库存', 1, 'DemoInventory', 0, '/meta-table/index', 0, 'demo_inventory:list',
       '{"title":"演示库存","icon":"ri:table-3","rank":5}', 1, 1, NOW(), 0
WHERE NOT EXISTS (SELECT 1 FROM sys_menu WHERE router_name = 'DemoInventory' AND deleted = 0);

INSERT INTO sys_menu (menu_name, menu_type, router_name, parent_id, path, is_button, permission, meta_info,
                      status, creator_id, create_time, deleted)
SELECT a.title, 0, '', m.menu_id, '', 1, 'demo_inventory:' || a.action, '{}', 1, 1, NOW(), 0
FROM sys_menu m
CROSS JOIN (VALUES ('新增库存', 'add'), ('修改库存', 'edit'), ('删除库存', 'remove')) a(title, action)
WHERE m.router_name = 'DemoInventory' AND m.deleted = 0
  AND NOT EXISTS (SELECT 1 FROM sys_menu WHERE permission = 'demo_inventory:' || a.action AND deleted = 0);

INSERT INTO sys_role_menu (role_id, menu_id)
SELECT r.role_id, m.menu_id FROM sys_role r CROSS JOIN sys_menu m
WHERE r.role_key = 'demo-visitor' AND m.deleted = 0 AND m.permission LIKE 'demo_inventory:%'
ON CONFLICT DO NOTHING;

INSERT INTO meta_demo_inventory (sku, name, quantity, description, creator_id, create_time, updater_id, update_time)
SELECT 'DEMO-001', '演示笔记本', 25, '可以新增、修改和删除；每日重置。', 1, NOW(), 1, NOW()
WHERE NOT EXISTS (SELECT 1 FROM meta_demo_inventory WHERE sku = 'DEMO-001');
