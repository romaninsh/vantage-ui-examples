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
 (4, 'Dan Doyle',  'dan',  '$argon2id$v=19$m=19456,t=2,p=1$/NZRcRpGl/WAnk0U9DzPQg$ueVIoNXHwUysN/qIX5T2dAyl7y/lf2lW4+OCvDcErbY', false),
-- workflow/make_thumbnails runs as the worker on the server. No password: it never signs in.
 (5, 'Thumbnail worker', 'worker@tickets', NULL, true);
SELECT setval(pg_get_serial_sequence('app_user', 'id'), 5);

-- Ben reports ticket 1 and assigned it to Cleo (a member). Cleo reports ticket 2 alone.
-- Dan is on nothing.
INSERT INTO ticket (id, title, description, reporter_id, assignee_id, epoch, created_at) VALUES
 (1, 'Login page is slow', 'It takes 8 s to sign in.', 2, 3, 1, now() - interval '2 days'),
 (2, 'Logo is blurry',     'The header logo looks soft on retina screens.', 3, NULL, 1, now() - interval '1 day');
SELECT setval(pg_get_serial_sequence('ticket', 'id'), 2);

-- The assignee is always a member (save_ticket adds them).
INSERT INTO ticket_member (id, ticket_id, user_id) VALUES (1, 1, 3);
SELECT setval(pg_get_serial_sequence('ticket_member', 'id'), 1);

-- One draft each for Ben and Cleo (no bytes), an image Ben attached to ticket 1, and
-- one Dan attached to it while he was on it (the admin has since taken him off).
-- The attached ones hold assets/logo.png as both sizes, for the media routes.
INSERT INTO image_db (id, name, content_type, ticket_id, state, created_by, created_at, size) VALUES
 ('019a0000-0000-7000-8000-00000000d0b1', 'ben-draft.png',  'image/png', NULL, 'pending', 2, now() - interval '1 minute', 228),
 ('019a0000-0000-7000-8000-00000000d0c1', 'cleo-draft.png', 'image/png', NULL, 'pending', 3, now() - interval '1 minute', 228),
 ('019a0000-0000-7000-8000-00000000a0a1', 'attached.png',   'image/png', 1,    'ready',   2, now() - interval '1 day',    228),
 ('019a0000-0000-7000-8000-00000000a0d1', 'dan-on-1.png',   'image/png', 1,    'ready',   4, now() - interval '1 day',    228);
UPDATE image_db SET
  content = decode('iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAAq0lEQVR42u3ZPQ6AMAiG4V7Gk3ltZxcPUVdjYn8o2ELeL2EzgWcyhZQIIarJOZ+lWm7gbb+OZ9UA7++XGVwKmAL5GmIE8Aui1FwDYAppaawFUEe0NtUEqCF6GmoDVBCuAb3NLABihKSRFUCEcA2QNrEEdCEAABgA1AaYXQAAAAAAwBbAnxgAAF5kawDcP+rZC60CcL9aDLHcDbFeD3HgCHNiCnHkC3NmJcR5bqOu8+MUIMuuAAAAAElFTkSuQmCC', 'base64'),
  thumb_size = 228
WHERE ticket_id IS NOT NULL;
UPDATE image_db SET thumb_content = content WHERE ticket_id IS NOT NULL;
UPDATE ticket SET description = description
  || E'\n![](image:019a0000-0000-7000-8000-00000000a0a1)\n![](image:019a0000-0000-7000-8000-00000000a0d1)' WHERE id = 1;
COMMIT;
