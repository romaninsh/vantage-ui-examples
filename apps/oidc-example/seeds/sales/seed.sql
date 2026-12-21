INSERT INTO claim (lead_id, claimed_by, claimed_by_name, name, phone, email, claimed_at) VALUES
  ('L-1001', 'p-denis', 'Denis', 'Laura Berzina',  '+371 2000 1001', 'laura@berzina.example',  1797100000),
  ('L-1002', 'p-denis', 'Denis', 'Marek Novak',    '+420 600 100 200', 'marek@novak.example',  1797103600),
  ('L-1003', 'p-peter', 'Peter', 'Ingrid Solberg', '+47 900 10 030', 'ingrid@solberg.example', 1797107200);

INSERT INTO event_lead (id, created_by, created_by_name, event, name, phone, email, created_at) VALUES
  ('E-2001', 'p-anna', 'Anna', 'Riga Retail Expo', 'Tomas Ozols',  '+371 2000 2001', 'tomas@ozols.example',  1797200000),
  ('E-2002', 'p-anna', 'Anna', 'Riga Retail Expo', 'Sofia Rossi',  '+39 333 200 2002', 'sofia@rossi.example', 1797203600);
