#!/bin/sh
# Make data/dinner.db from scratch: tonight's menu (100 dishes) and three requests.
set -eu
cd "$(dirname "$0")"
mkdir -p data
rm -f data/dinner.db
sqlite3 data/dinner.db <<'SQL'
CREATE TABLE app_user (id TEXT PRIMARY KEY, name TEXT NOT NULL, login TEXT NOT NULL UNIQUE);
CREATE TABLE session (id TEXT PRIMARY KEY, uid TEXT REFERENCES app_user(id));
-- allergens: lower-case names separated by commas, '' for none.
-- stock: portions the kitchen has left tonight.
CREATE TABLE kitchen (id TEXT PRIMARY KEY, open INTEGER NOT NULL DEFAULT 1);
INSERT INTO kitchen VALUES ('tonight', 1);
CREATE TABLE menu_item (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  course TEXT NOT NULL CHECK (course IN ('starter', 'main')),
  allergens TEXT NOT NULL DEFAULT '',
  stock INTEGER NOT NULL
);
-- One incoming message. `state` is new or placed; a request the classifier gave
-- up on keeps `new` and gets `dead_at`, with its letter in request_dead.
CREATE TABLE request (
  id TEXT PRIMARY KEY,
  channel TEXT NOT NULL,
  sender TEXT NOT NULL,
  body TEXT NOT NULL,
  received_at TEXT NOT NULL,
  origin TEXT NOT NULL DEFAULT 'typed',
  chaos INTEGER,
  state TEXT NOT NULL DEFAULT 'new',
  picked_at TEXT,
  reading TEXT,
  confidence REAL,
  order_id TEXT,
  attempts INTEGER NOT NULL DEFAULT 0,
  error TEXT,
  dead_at TEXT,
  archived_at TEXT,
  finished_at TEXT,
  timing TEXT,
  problem TEXT,
  tokens_in INTEGER NOT NULL DEFAULT 0,
  tokens_out INTEGER NOT NULL DEFAULT 0,
  cost REAL NOT NULL DEFAULT 0
);
CREATE TABLE request_dead (
  id TEXT PRIMARY KEY,
  workflow TEXT NOT NULL,
  source_id TEXT NOT NULL,
  payload TEXT,
  reason TEXT NOT NULL,
  details TEXT,
  attempts INTEGER NOT NULL DEFAULT 0,
  failed_at TEXT NOT NULL,
  redriven_at TEXT,
  dismissed_at TEXT,
  tokens_in INTEGER,
  tokens_out INTEGER,
  cost REAL
);
CREATE TABLE dinner_order (
  id TEXT PRIMARY KEY,
  request_id TEXT NOT NULL REFERENCES request(id),
  placed_at TEXT NOT NULL,
  people INTEGER NOT NULL
);
CREATE TABLE order_line (
  id TEXT PRIMARY KEY,
  order_id TEXT NOT NULL REFERENCES dinner_order(id),
  person TEXT NOT NULL,
  item TEXT NOT NULL REFERENCES menu_item(id),
  quantity INTEGER NOT NULL,
  note TEXT
);
INSERT INTO app_user VALUES ('1', 'Kitchen desk', 'desk@dinner.example');
INSERT INTO menu_item (id, name, course, allergens, stock) VALUES
 ('S01', 'Marinated olives', 'starter', '', 40),
 ('S02', 'Hummus with flatbread', 'starter', 'sesame,gluten', 35),
 ('S03', 'Baba ganoush', 'starter', 'sesame', 20),
 ('S04', 'Tomato bruschetta', 'starter', 'gluten', 30),
 ('S05', 'Garlic bread', 'starter', 'gluten,milk', 40),
 ('S06', 'Leek and potato soup', 'starter', 'milk', 25),
 ('S07', 'Tomato and basil soup', 'starter', '', 25),
 ('S08', 'Miso soup', 'starter', 'soy', 30),
 ('S09', 'Chicken satay skewers', 'starter', 'peanuts,soy', 18),
 ('S10', 'Prawn cocktail', 'starter', 'crustaceans,egg', 15),
 ('S11', 'Smoked salmon blini', 'starter', 'fish,gluten,milk', 16),
 ('S12', 'Caesar salad', 'starter', 'fish,egg,milk,gluten', 22),
 ('S13', 'Greek salad', 'starter', 'milk', 22),
 ('S14', 'Caprese salad', 'starter', 'milk', 20),
 ('S15', 'Waldorf salad', 'starter', 'nuts,celery,egg', 12),
 ('S16', 'Beetroot and goat cheese salad', 'starter', 'milk,nuts', 14),
 ('S17', 'Vegetable spring rolls', 'starter', 'gluten,soy', 30),
 ('S18', 'Duck spring rolls', 'starter', 'gluten,soy', 14),
 ('S19', 'Vegetable samosas', 'starter', 'gluten', 28),
 ('S20', 'Onion bhaji', 'starter', '', 28),
 ('S21', 'Falafel with tahini', 'starter', 'sesame', 26),
 ('S22', 'Stuffed vine leaves', 'starter', '', 20),
 ('S23', 'Halloumi fries', 'starter', 'milk', 18),
 ('S24', 'Calamari', 'starter', 'molluscs,gluten', 15),
 ('S25', 'Salt and pepper squid', 'starter', 'molluscs', 12),
 ('S26', 'Chicken wings', 'starter', '', 24),
 ('S27', 'Pork gyoza', 'starter', 'gluten,soy,sesame', 20),
 ('S28', 'Vegetable gyoza', 'starter', 'gluten,soy,sesame', 20),
 ('S29', 'Edamame', 'starter', 'soy', 30),
 ('S30', 'Chicken liver pate', 'starter', 'milk,gluten', 10),
 ('S31', 'Mushroom arancini', 'starter', 'milk,gluten,egg', 16),
 ('S32', 'Burrata with pesto', 'starter', 'milk,nuts', 12),
 ('S33', 'Tuna tartare', 'starter', 'fish,soy,sesame', 8),
 ('S34', 'Beef carpaccio', 'starter', 'milk', 10),
 ('S35', 'Scotch egg', 'starter', 'egg,gluten', 14),
 ('S36', 'Nachos with salsa', 'starter', 'milk', 25),
 ('S37', 'Guacamole and chips', 'starter', '', 25),
 ('S38', 'Tzatziki with pitta', 'starter', 'milk,gluten', 22),
 ('S39', 'Roasted pepper dip', 'starter', 'nuts', 15),
 ('S40', 'Charcuterie plate', 'starter', 'gluten', 10),
 ('M01', 'Grilled chicken with herbs', 'main', '', 2),
 ('M02', 'Chicken tikka masala', 'main', 'milk,nuts', 20),
 ('M03', 'Butter chicken', 'main', 'milk,nuts', 18),
 ('M04', 'Chicken katsu curry', 'main', 'gluten,egg,soy', 16),
 ('M05', 'Thai green chicken curry', 'main', 'fish,crustaceans', 18),
 ('M06', 'Thai red vegetable curry', 'main', '', 18),
 ('M07', 'Massaman beef curry', 'main', 'peanuts,fish', 12),
 ('M08', 'Chickpea and spinach curry', 'main', '', 22),
 ('M09', 'Lamb rogan josh', 'main', 'milk', 14),
 ('M10', 'Vegetable korma', 'main', 'milk,nuts', 15),
 ('M11', 'Prawn jalfrezi', 'main', 'crustaceans', 12),
 ('M12', 'Dal makhani', 'main', 'milk', 20),
 ('M13', 'Beef lasagne', 'main', 'gluten,milk,egg', 16),
 ('M14', 'Vegetable lasagne', 'main', 'gluten,milk,egg', 14),
 ('M15', 'Spaghetti bolognese', 'main', 'gluten', 20),
 ('M16', 'Spaghetti carbonara', 'main', 'gluten,egg,milk', 18),
 ('M17', 'Penne arrabbiata', 'main', 'gluten', 20),
 ('M18', 'Pesto linguine', 'main', 'gluten,milk,nuts', 15),
 ('M19', 'Seafood linguine', 'main', 'gluten,crustaceans,molluscs', 10),
 ('M20', 'Mushroom risotto', 'main', 'milk', 16),
 ('M21', 'Butternut squash risotto', 'main', 'milk', 14),
 ('M22', 'Margherita pizza', 'main', 'gluten,milk', 25),
 ('M23', 'Pepperoni pizza', 'main', 'gluten,milk', 25),
 ('M24', 'Four cheese pizza', 'main', 'gluten,milk', 15),
 ('M25', 'Vegan garden pizza', 'main', 'gluten', 12),
 ('M26', 'Beef burger with fries', 'main', 'gluten,egg,milk,sesame', 20),
 ('M27', 'Chicken burger with fries', 'main', 'gluten,egg,sesame', 18),
 ('M28', 'Bean burger with fries', 'main', 'gluten,sesame', 14),
 ('M29', 'Fish and chips', 'main', 'fish,gluten', 18),
 ('M30', 'Grilled salmon with greens', 'main', 'fish', 14),
 ('M31', 'Sea bass with fennel', 'main', 'fish', 10),
 ('M32', 'Cod in parsley sauce', 'main', 'fish,milk', 12),
 ('M33', 'Tuna steak with salsa', 'main', 'fish', 8),
 ('M34', 'Sirloin steak with chips', 'main', '', 10),
 ('M35', 'Ribeye steak with chips', 'main', '', 8),
 ('M36', 'Steak and ale pie', 'main', 'gluten,milk,egg', 12),
 ('M37', 'Chicken and leek pie', 'main', 'gluten,milk,egg', 12),
 ('M38', 'Shepherd''s pie', 'main', 'milk', 14),
 ('M39', 'Cottage pie', 'main', 'milk', 14),
 ('M40', 'Sausages and mash', 'main', 'gluten,milk', 16),
 ('M41', 'Roast chicken with vegetables', 'main', '', 12),
 ('M42', 'Roast beef with Yorkshire pudding', 'main', 'gluten,egg,milk', 10),
 ('M43', 'Slow-cooked lamb shank', 'main', 'celery', 8),
 ('M44', 'Pork belly with apple', 'main', '', 10),
 ('M45', 'Duck breast with cherry sauce', 'main', '', 8),
 ('M46', 'Beef stroganoff', 'main', 'milk', 12),
 ('M47', 'Chilli con carne', 'main', '', 20),
 ('M48', 'Three bean chilli', 'main', '', 18),
 ('M49', 'Chicken fajitas', 'main', 'gluten,milk', 16),
 ('M50', 'Beef burrito', 'main', 'gluten,milk', 14),
 ('M51', 'Pad thai with prawns', 'main', 'peanuts,crustaceans,egg,fish', 14),
 ('M52', 'Pad thai with tofu', 'main', 'peanuts,soy,egg', 12),
 ('M53', 'Chicken chow mein', 'main', 'gluten,soy,egg', 18),
 ('M54', 'Beef in black bean sauce', 'main', 'soy', 12),
 ('M55', 'Sweet and sour chicken', 'main', 'gluten', 16),
 ('M56', 'Kung pao chicken', 'main', 'peanuts,soy', 12),
 ('M57', 'Teriyaki salmon bowl', 'main', 'fish,soy,sesame', 12),
 ('M58', 'Chicken ramen', 'main', 'gluten,soy,egg', 14),
 ('M59', 'Vegetable paella', 'main', '', 12),
 ('M60', 'Stuffed peppers with rice', 'main', '', 14);
-- A late service: three to six portions of everything, so dishes run out.
UPDATE menu_item SET stock = 3 + (CAST(substr(id, 2) AS INTEGER) % 4);
UPDATE menu_item SET stock = 2 WHERE id = 'M01';
INSERT INTO request (id, channel, sender, body, received_at) VALUES
 ('r1', 'email', 'office@harbourlaw.example',
  'Dinner for three tonight please. Peter wants a chicken, no starter for him. Jack would like olives to start and then a curry, but he is allergic to nuts. And peter wants two hummus starters and no main.',
  '2026-12-12T16:40:00Z'),
 ('r2', 'whatsapp', '+44 7700 900123',
  'Hi, three of us from Northgate Surveyors tonight: Asha, Bram and Coral. All three will have the tomato and basil soup to start, then the grilled chicken with herbs. Nobody has any allergies. Thanks!',
  '2026-12-12T16:52:00Z'),
 ('r3', 'web', 'lena@tidewater.example',
  'Two for dinner. Lena: edamame, then the three bean chilli. Marko: onion bhaji, then the chickpea and spinach curry. No allergies.',
  '2026-12-12T17:05:00Z');
SQL
echo "data/dinner.db: 100 dishes, 3 requests"
