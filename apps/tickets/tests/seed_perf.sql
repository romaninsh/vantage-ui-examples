-- On top of seed.sql: 50 more tickets of Ben's, each with Cleo as a member and two
-- attached images (seed.sql's logo as both sizes), for the list's performance pass.
-- Re-runnable.
BEGIN;
DELETE FROM image_db WHERE name LIKE 'perf-%';
DELETE FROM ticket WHERE title LIKE 'Perf ticket %';
INSERT INTO ticket (title, description, reporter_id, assignee_id, epoch, created_at)
SELECT 'Perf ticket ' || n, 'Generated for the performance pass.', 2, 3, 1, now() - (n || ' minutes')::interval
FROM generate_series(1, 50) AS n;
INSERT INTO ticket_member (ticket_id, user_id)
SELECT id, 3 FROM ticket WHERE title LIKE 'Perf ticket %';
INSERT INTO image_db (id, name, content_type, ticket_id, state, created_by, size, thumb_size, content, thumb_content)
SELECT md5(t.id::text || '-' || k)::uuid::text, 'perf-' || t.id || '-' || k || '.png', 'image/png', t.id, 'ready', 2, 228, 228,
  logo.content, logo.content
FROM ticket t CROSS JOIN generate_series(1, 2) AS k
CROSS JOIN (SELECT content FROM image_db WHERE id = '019a0000-0000-7000-8000-00000000a0a1') AS logo
WHERE t.title LIKE 'Perf ticket %';
COMMIT;
