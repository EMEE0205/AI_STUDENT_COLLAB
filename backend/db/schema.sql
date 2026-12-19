-- ============================================================================
-- ACE TeamUp - PostgreSQL schema (PostgreSQL 14+, Supabase compatible)
-- Independent prototype: no ACE database / API access is assumed.
-- Run this file once on an empty database, then run db/seed.sql.
-- ============================================================================

-- ---------- Enumerations ----------------------------------------------------
CREATE TYPE skill_level       AS ENUM ('beginner', 'intermediate', 'advanced');
CREATE TYPE visibility_level  AS ENUM ('everyone', 'event_only', 'hidden');
CREATE TYPE invitation_kind   AS ENUM ('invite', 'join_request');
CREATE TYPE invitation_status AS ENUM ('pending', 'accepted', 'declined', 'withdrawn', 'expired');
CREATE TYPE team_status       AS ENUM ('open', 'full', 'closed');
CREATE TYPE task_status       AS ENUM ('todo', 'in_progress', 'done');
CREATE TYPE connection_status AS ENUM ('pending', 'accepted', 'declined', 'withdrawn');
CREATE TYPE conversation_kind  AS ENUM ('direct', 'team');

-- ---------- Fixed taxonomy (roles and skills) -------------------------------
CREATE TABLE roles (
    id          smallserial PRIMARY KEY,
    name        text NOT NULL UNIQUE,
    description text
);

CREATE TABLE skills (
    id       serial PRIMARY KEY,
    name     text NOT NULL UNIQUE,
    role_id  smallint NOT NULL REFERENCES roles(id),
    is_core  boolean NOT NULL DEFAULT false   -- used when an event lists no required skills for a role
);
CREATE INDEX idx_skills_role ON skills(role_id);

-- ---------- Students --------------------------------------------------------
CREATE TABLE students (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    auth_user_id       uuid UNIQUE,                        -- Supabase auth.users.id (null for seed data)
    name               text NOT NULL CHECK (length(btrim(name)) > 0),
    email              text NOT NULL,
    college            text NOT NULL CHECK (length(btrim(college)) > 0),
    email_verified     boolean NOT NULL DEFAULT false,     -- true for profiles created through sign-up
    phone              text,                               -- PRIVATE: shown only after a connection
    bio                text,
    visibility         visibility_level NOT NULL DEFAULT 'everyone',
    projects_count     integer NOT NULL DEFAULT 0 CHECK (projects_count >= 0),
    competitions_count integer NOT NULL DEFAULT 0 CHECK (competitions_count >= 0),
    is_sample          boolean NOT NULL DEFAULT false,     -- demo data must be labelled as sample
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_students_email ON students (lower(email));
CREATE INDEX idx_students_college ON students (college);

CREATE TABLE student_skills (
    student_id uuid    NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    skill_id   integer NOT NULL REFERENCES skills(id),
    level      skill_level NOT NULL,                       -- self-declared
    proof_link text CHECK (proof_link IS NULL OR proof_link ~* '^https?://'),
    updated_at timestamptz NOT NULL DEFAULT now(),

    PRIMARY KEY (student_id, skill_id)
);
CREATE INDEX idx_student_skills_skill ON student_skills (skill_id);

CREATE TABLE student_preferred_roles (
    student_id uuid     NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    role_id    smallint NOT NULL REFERENCES roles(id),
    PRIMARY KEY (student_id, role_id)
);
CREATE INDEX idx_pref_roles_role ON student_preferred_roles (role_id);

CREATE TABLE student_preferences (
    student_id     uuid PRIMARY KEY REFERENCES students(id) ON DELETE CASCADE,
    interests      text[]   NOT NULL DEFAULT '{}',
    weekdays       boolean  NOT NULL DEFAULT false,
    weekends       boolean  NOT NULL DEFAULT false,
    hours_per_week smallint NOT NULL DEFAULT 0 CHECK (hours_per_week BETWEEN 0 AND 80)
);

CREATE TABLE notification_settings (
    student_id   uuid PRIMARY KEY REFERENCES students(id) ON DELETE CASCADE,
    invites      boolean NOT NULL DEFAULT true,   -- invitation / join request alerts
    team_updates boolean NOT NULL DEFAULT true,   -- member joined, team full ...
    deadlines    boolean NOT NULL DEFAULT true    -- event deadline close
);

-- ---------- Events (sample data in the prototype) ---------------------------
CREATE TABLE events (
    id                    serial PRIMARY KEY,
    name                  text NOT NULL,
    theme                 text,
    themes                text[] NOT NULL DEFAULT '{}',   -- lowercase tags used for interest matching
    start_date            date,
    end_date              date,
    registration_deadline date,
    team_size_min         smallint NOT NULL DEFAULT 2,
    team_size_max         smallint NOT NULL DEFAULT 5,
    is_sample             boolean NOT NULL DEFAULT true,
    created_at            timestamptz NOT NULL DEFAULT now(),
    CHECK (team_size_min <= team_size_max)
);

CREATE TABLE event_required_skills (
    event_id integer NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    skill_id integer NOT NULL REFERENCES skills(id),
    PRIMARY KEY (event_id, skill_id)
);

-- ---------- Teams -----------------------------------------------------------
CREATE TABLE teams (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id   integer NOT NULL REFERENCES events(id),
    name       text NOT NULL CHECK (length(btrim(name)) > 0),
    goal       text,
    max_size   smallint NOT NULL DEFAULT 4 CHECK (max_size BETWEEN 2 AND 10),
    status     team_status NOT NULL DEFAULT 'open',
    created_by uuid NOT NULL REFERENCES students(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (id, event_id)
);
CREATE INDEX idx_teams_event ON teams (event_id);

-- event_id is repeated here so the database itself enforces "one team per student per event"
CREATE TABLE team_members (
    team_id        uuid     NOT NULL,
    event_id       integer  NOT NULL,
    student_id     uuid     NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    role_id        smallint REFERENCES roles(id),
    is_lead        boolean  NOT NULL DEFAULT false,
    joined_at      timestamptz NOT NULL DEFAULT now(),
    last_active_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (team_id, student_id),
    UNIQUE (student_id, event_id),
    FOREIGN KEY (team_id, event_id) REFERENCES teams(id, event_id) ON DELETE CASCADE
);
CREATE INDEX idx_team_members_student ON team_members (student_id);

CREATE TABLE team_needed_roles (
    team_id uuid     NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    role_id smallint NOT NULL REFERENCES roles(id),
    PRIMARY KEY (team_id, role_id)
);

-- ---------- Invitations and join requests -----------------------------------
CREATE TABLE invitations (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    kind         invitation_kind NOT NULL,
    team_id      uuid NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    sender_id    uuid NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    receiver_id  uuid NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    role_id      smallint REFERENCES roles(id),
    message      text NOT NULL CHECK (length(btrim(message)) BETWEEN 1 AND 500),
    status       invitation_status NOT NULL DEFAULT 'pending',
    created_at   timestamptz NOT NULL DEFAULT now(),
    expires_at   timestamptz NOT NULL DEFAULT (now() + interval '7 days'),
    responded_at timestamptz,
    CHECK (sender_id <> receiver_id)
);
CREATE UNIQUE INDEX uq_invitation_pending
    ON invitations (team_id, sender_id, receiver_id, kind) WHERE status = 'pending';
CREATE INDEX idx_invitations_receiver ON invitations (receiver_id, status);
CREATE INDEX idx_invitations_sender   ON invitations (sender_id, created_at);

-- ---------- Team workspace --------------------------------------------------
CREATE TABLE team_tasks (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    team_id    uuid NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    title      text NOT NULL CHECK (length(btrim(title)) > 0),
    owner_id   uuid REFERENCES students(id) ON DELETE SET NULL,
    status     task_status NOT NULL DEFAULT 'todo',
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_team_tasks_team ON team_tasks (team_id);

CREATE TABLE team_links (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    team_id    uuid NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    label      text NOT NULL CHECK (length(btrim(label)) > 0),   -- e.g. WhatsApp, Drive, GitHub
    url        text NOT NULL CHECK (url ~* '^https?://'),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_team_links_team ON team_links (team_id);

-- ---------- Safety ----------------------------------------------------------
CREATE TABLE blocks (
    blocker_id uuid NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    blocked_id uuid NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (blocker_id, blocked_id),
    CHECK (blocker_id <> blocked_id)
);

CREATE TABLE reports (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    reporter_id uuid NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    target_id   uuid NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    reason      text NOT NULL CHECK (reason IN ('spam','fake_profile','harassment','inappropriate','other')),
    details     text,
    status      text NOT NULL DEFAULT 'open',
    created_at  timestamptz NOT NULL DEFAULT now(),
    CHECK (reporter_id <> target_id)
);

-- ---------- Notifications and audit log -------------------------------------
CREATE TABLE notifications (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id uuid NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    type       text NOT NULL,
    message    text NOT NULL,
    data       jsonb NOT NULL DEFAULT '{}',
    is_read    boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_notifications_student ON notifications (student_id, is_read, created_at DESC);

CREATE TABLE audit_log (            -- who did what (also used later to log AI-agent actions)
    id         bigserial PRIMARY KEY,
    student_id uuid REFERENCES students(id) ON DELETE SET NULL,
    action     text NOT NULL,
    detail     jsonb NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now()
);

-- ---------- Student connections --------------------------------------------
CREATE TABLE connections (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    requester_id uuid NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    addressee_id uuid NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    status       connection_status NOT NULL DEFAULT 'pending',
    message      text CHECK (message IS NULL OR length(message) <= 300),
    created_at   timestamptz NOT NULL DEFAULT now(),
    responded_at timestamptz,
    CHECK (requester_id <> addressee_id)
);
CREATE UNIQUE INDEX uq_connections_pair
    ON connections (LEAST(requester_id, addressee_id), GREATEST(requester_id, addressee_id));
CREATE INDEX idx_connections_addressee_status ON connections (addressee_id, status, created_at DESC);
CREATE INDEX idx_connections_requester_status ON connections (requester_id, status, created_at DESC);

-- ---------- Conversations and messages -------------------------------------
CREATE TABLE conversations (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    kind          conversation_kind NOT NULL,
    team_id       uuid REFERENCES teams(id) ON DELETE CASCADE,
    connection_id uuid REFERENCES connections(id) ON DELETE CASCADE,
    created_at    timestamptz NOT NULL DEFAULT now(),
    CHECK (
        (kind = 'team' AND team_id IS NOT NULL AND connection_id IS NULL)
        OR (kind = 'direct' AND team_id IS NULL AND connection_id IS NOT NULL)
    )
);
CREATE UNIQUE INDEX uq_team_conversation ON conversations (team_id) WHERE kind = 'team';
CREATE UNIQUE INDEX uq_direct_conversation ON conversations (connection_id) WHERE kind = 'direct';

CREATE TABLE conversation_members (
    conversation_id uuid NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    student_id      uuid NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    last_read_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (conversation_id, student_id)
);
CREATE INDEX idx_conversation_members_student ON conversation_members (student_id, conversation_id);

CREATE TABLE messages (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id uuid NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    sender_id       uuid NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    body            text NOT NULL CHECK (length(body) BETWEEN 1 AND 1000),
    created_at      timestamptz NOT NULL DEFAULT now(),
    deleted_at      timestamptz
);
CREATE INDEX idx_messages_conversation_created ON messages (conversation_id, created_at, id);
CREATE INDEX idx_messages_sender_created ON messages (sender_id, created_at DESC);

-- ---------- Shared team checklists, notes, activity ------------------------
CREATE TABLE checklists (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    team_id    uuid NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    title      text NOT NULL CHECK (length(btrim(title)) BETWEEN 1 AND 100),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_checklists_team ON checklists (team_id, created_at);

CREATE TABLE checklist_items (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    checklist_id uuid NOT NULL REFERENCES checklists(id) ON DELETE CASCADE,
    text         text NOT NULL CHECK (length(btrim(text)) BETWEEN 1 AND 300),
    done         boolean NOT NULL DEFAULT false,
    done_by      uuid REFERENCES students(id) ON DELETE SET NULL,
    done_at      timestamptz,
    assignee_id  uuid REFERENCES students(id) ON DELETE SET NULL,
    due_date     date,
    position     integer NOT NULL DEFAULT 0,
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_checklist_items_order ON checklist_items (checklist_id, position, created_at);

CREATE TABLE team_notes (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    team_id    uuid NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    title      text NOT NULL CHECK (length(btrim(title)) BETWEEN 1 AND 100),
    body       text NOT NULL DEFAULT '',
    version    integer NOT NULL DEFAULT 1 CHECK (version > 0),
    updated_by uuid REFERENCES students(id) ON DELETE SET NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_team_notes_team ON team_notes (team_id, updated_at DESC);

CREATE TABLE team_activity (
    id          bigserial PRIMARY KEY,
    team_id     uuid NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    actor_id    uuid REFERENCES students(id) ON DELETE SET NULL,
    action      text NOT NULL,
    summary     text NOT NULL,
    entity_type text NOT NULL,
    entity_id   uuid,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_team_activity_team ON team_activity (team_id, created_at DESC);

-- Teams automatically receive a chat, and membership mirrors team membership.
CREATE OR REPLACE FUNCTION create_team_conversation() RETURNS trigger AS $$
DECLARE conversation_uuid uuid;
BEGIN
    INSERT INTO conversations (kind, team_id) VALUES ('team', NEW.id)
    ON CONFLICT (team_id) WHERE kind = 'team' DO NOTHING
    RETURNING id INTO conversation_uuid;
    IF conversation_uuid IS NULL THEN
        SELECT id INTO conversation_uuid FROM conversations WHERE kind = 'team' AND team_id = NEW.id;
    END IF;
    INSERT INTO conversation_members (conversation_id, student_id)
        SELECT conversation_uuid, student_id FROM team_members WHERE team_id = NEW.id
        ON CONFLICT DO NOTHING;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER trg_team_conversation_created AFTER INSERT ON teams
    FOR EACH ROW EXECUTE FUNCTION create_team_conversation();

CREATE OR REPLACE FUNCTION sync_team_conversation_member() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO conversation_members (conversation_id, student_id)
        SELECT id, NEW.student_id FROM conversations
        WHERE kind = 'team' AND team_id = NEW.team_id
        ON CONFLICT DO NOTHING;
        RETURN NEW;
    END IF;
    DELETE FROM conversation_members cm USING conversations c
    WHERE c.id = cm.conversation_id AND c.kind = 'team' AND c.team_id = OLD.team_id
      AND cm.student_id = OLD.student_id;
    RETURN OLD;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER trg_team_conversation_member_added AFTER INSERT ON team_members
    FOR EACH ROW EXECUTE FUNCTION sync_team_conversation_member();
CREATE TRIGGER trg_team_conversation_member_removed AFTER DELETE ON team_members
    FOR EACH ROW EXECUTE FUNCTION sync_team_conversation_member();

CREATE OR REPLACE FUNCTION create_direct_conversation() RETURNS trigger AS $$
DECLARE conversation_uuid uuid;
BEGIN
    IF NEW.status <> 'accepted' THEN
        RETURN NEW;
    END IF;
    INSERT INTO conversations (kind, connection_id) VALUES ('direct', NEW.id)
    ON CONFLICT (connection_id) WHERE kind = 'direct' DO NOTHING
    RETURNING id INTO conversation_uuid;
    IF conversation_uuid IS NULL THEN
        SELECT id INTO conversation_uuid FROM conversations WHERE kind = 'direct' AND connection_id = NEW.id;
    END IF;
    INSERT INTO conversation_members (conversation_id, student_id)
        VALUES (conversation_uuid, NEW.requester_id), (conversation_uuid, NEW.addressee_id)
        ON CONFLICT DO NOTHING;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER trg_connection_direct_conversation
    AFTER INSERT OR UPDATE OF status ON connections
    FOR EACH ROW EXECUTE FUNCTION create_direct_conversation();

-- ---------- Keep students.updated_at fresh ----------------------------------
CREATE OR REPLACE FUNCTION touch_updated_at() RETURNS trigger AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_students_updated
    BEFORE UPDATE ON students
    FOR EACH ROW EXECUTE FUNCTION touch_updated_at();

-- ---------- Security: block direct public access ----------------------------
-- Supabase exposes tables through a public REST API unless row level security is on.
-- Enabling RLS with NO policies means only the backend's database role can read or write.
-- (The backend connects with the table-owner role, which bypasses RLS.)
DO $$
DECLARE t record;
BEGIN
    FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t.tablename);
    END LOOP;
END $$;
