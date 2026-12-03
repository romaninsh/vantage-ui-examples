-- Replaces every row. Password for every user: flags-demo-pw (argon2id).
BEGIN;
DELETE FROM image_db;
DELETE FROM ticket_member;
DELETE FROM ticket;
DELETE FROM app_session;
DELETE FROM app_user;

INSERT INTO app_user (id, name, login, password_hash, is_admin) VALUES
 (1, 'Ada Admin',  'ada',  '$argon2id$v=19$m=19456,t=2,p=1$/NZRcRpGl/WAnk0U9DzPQg$ueVIoNXHwUysN/qIX5T2dAyl7y/lf2lW4+OCvDcErbY', true),
 (2, 'Ben Brook',  'ben',  '$argon2id$v=19$m=19456,t=2,p=1$/NZRcRpGl/WAnk0U9DzPQg$ueVIoNXHwUysN/qIX5T2dAyl7y/lf2lW4+OCvDcErbY', false),
 (3, 'Cleo Croft', 'cleo', '$argon2id$v=19$m=19456,t=2,p=1$/NZRcRpGl/WAnk0U9DzPQg$ueVIoNXHwUysN/qIX5T2dAyl7y/lf2lW4+OCvDcErbY', false),
 (4, 'Dan Doyle',  'dan',  '$argon2id$v=19$m=19456,t=2,p=1$/NZRcRpGl/WAnk0U9DzPQg$ueVIoNXHwUysN/qIX5T2dAyl7y/lf2lW4+OCvDcErbY', false);
SELECT setval(pg_get_serial_sequence('app_user', 'id'), 4);

-- Ben reports ticket 1 and assigned it to Cleo (a member). Cleo reports ticket 2 alone.
-- Dan is on nothing.
INSERT INTO ticket (id, title, description, reporter_id, assignee_id, epoch, created_at) VALUES
 (1, 'Login page is slow', 'It takes 8 s to sign in.', 2, 3, 1, now() - interval '2 days'),
 (2, 'Logo is blurry',     'The header logo looks soft on retina screens.', 3, NULL, 1, now() - interval '1 day');
SELECT setval(pg_get_serial_sequence('ticket', 'id'), 2);

-- The assignee is always a member (save_ticket adds them).
INSERT INTO ticket_member (id, ticket_id, user_id) VALUES (1, 1, 3);
SELECT setval(pg_get_serial_sequence('ticket_member', 'id'), 1);

-- One draft each for Ben and Cleo, and an image attached to ticket 1 (no bytes:
-- the access tests read rows, not files).
INSERT INTO image_db (id, name, content_type, ticket_id, state, created_by, created_at, size) VALUES
 ('019a0000-0000-7000-8000-00000000d0b1', 'ben-draft.png',  'image/png', NULL, 'pending', 2, now() - interval '1 minute', 228),
 ('019a0000-0000-7000-8000-00000000d0c1', 'cleo-draft.png', 'image/png', NULL, 'pending', 3, now() - interval '1 minute', 228),
 ('019a0000-0000-7000-8000-00000000a0a1', 'attached.png',   'image/png', 1,    'ready',   2, now() - interval '1 day',    228);
UPDATE ticket SET description = description || E'\n![](image:019a0000-0000-7000-8000-00000000a0a1)' WHERE id = 1;
COMMIT;
