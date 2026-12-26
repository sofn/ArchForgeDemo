-- What a visitor reads first: one notice in the admin console, one article on the C-end site.
INSERT INTO sys_notice (notice_title, notice_type, notice_content, status, creator_id, create_time, remark, deleted)
SELECT '这是演示环境，每天凌晨重置', 1,
       '这里的数据每天凌晨 4 点恢复到初始状态，请不要填写真实信息。' ||
       '公开账号：demo（系统管理只读，任务和文章可以增删改）、demo.lead、demo.dev、demo.market（对比数据范围）。' ||
       '密码都是 ' || :'demo_password' || '。系统管理页面里的新增、修改、删除按钮会提示"没有访问权限"；' ||
       '上传、注册和修改密码在演示环境不开放。',
       1, 1, NOW(), '演示站', 0
WHERE NOT EXISTS (SELECT 1 FROM sys_notice WHERE remark = '演示站' AND deleted = 0);

INSERT INTO cms_article (category_id, title, slug, summary, content, author_id, status, publish_time, creator_id,
                         create_time, deleted)
SELECT c.id, '欢迎来到 ArchForge 演示站', 'welcome-to-the-demo', '怎么登录、能做什么、数据什么时候重置。',
       E'## 这是什么\n\n这是 ArchForge 的在线演示。你现在看到的是 C 端站点；管理台在 https://' || :'admin_host' ||
       E' 。\n\n## 怎么登录\n\n两边用同一批账号，密码都是 `' || :'demo_password' || E'`：\n\n' ||
       E'- `demo`：系统管理的页面只能看（点新增、修改、删除会提示"没有访问权限"）；任务和文章可以新建、修改、删除，' ||
       E'文章可以审核、退回、发布、定时。\n' ||
       E'- `demo.lead`、`demo.dev`、`demo.market`：只有任务和仪表盘，用来对比数据范围（分别看到 6、4、4 条任务）。\n\n' ||
       E'## 可以试什么\n\n1. 在这里登录后点"写文章"投一篇稿。\n2. 到管理台的"内容管理"里退回它并写明原因，或者定一个发布时间。\n' ||
       E'3. 回到这里的"我的文章"看退回原因，改完再提交。\n\n' ||
       E'## 注意\n\n- 数据每天凌晨 4 点恢复到初始状态。\n- 账号是公开的，别人能看到你写的内容，请不要填写真实信息。\n' ||
       E'- 上传、注册和修改密码在演示环境不开放。',
       u.user_id, 'PUBLISHED', NOW(), u.user_id, NOW(), 0
FROM cms_category c
         JOIN sys_user u ON u.username = 'demo' AND u.deleted = 0
WHERE c.slug = 'getting-started'
  AND c.deleted = 0
  AND NOT EXISTS (SELECT 1 FROM cms_article a WHERE a.slug = 'welcome-to-the-demo' AND a.deleted = 0);
