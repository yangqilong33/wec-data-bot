CREATE TABLE app.wec_races (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  season integer NOT NULL,
  round integer NOT NULL,
  name text NOT NULL,
  country text NOT NULL,
  circuit text NOT NULL,
  month text NOT NULL,
  format text NOT NULL,
  UNIQUE (season, round)
);
CREATE TABLE app.wec_standings (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  season integer NOT NULL,
  category text NOT NULL,
  pos integer NOT NULL,
  entity text NOT NULL,
  car_number text,
  manufacturer text,
  team text,
  drivers jsonb,
  points integer NOT NULL,
  UNIQUE (season, category, pos, entity)
);