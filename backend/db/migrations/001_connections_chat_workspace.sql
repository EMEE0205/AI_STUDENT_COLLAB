-- Add connections, chat, shared checklists, notes, and team activity.
-- Safe to apply to an existing ACE TeamUp database after the base schema.

DO $$ BEGIN
    CREATE TYPE connection_status AS ENUM ('pending', 'accepted', 'declined', 'withdrawn');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;
DO $$ BEGIN
    CREATE TYPE conversation_kind AS ENUM ('direct', 'team');
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

CREATE TABLE IF NOT EXISTS connections (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    requester_id uuid NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    addressee_id uuid NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    status       connection_status NOT NULL DEFAULT 'pending',
    message      text CHECK (message IS NULL OR length(message) <= 300),
    created_at   timestamptz NOT NULL DEFAULT now(),
    responded_at timestamptz,
    CHECK (requester_id <> addressee_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_connections_pair
    ON connections (LEAST(requester_id, addressee_id), GREATEST(requester_id, addressee_id));
CREATE INDEX IF NOT EXISTS idx_connections_addressee_status ON connections (addressee_id, status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_connections_requester_status ON connections (requester_id, status, created_at DESC);

CREATE TABLE IF NOT EXISTS conversations (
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
CREATE UNIQUE INDEX IF NOT EXISTS uq_team_conversation ON conversations (team_id) WHERE kind = 'team';
CREATE UNIQUE INDEX IF NOT EXISTS uq_direct_conversation ON conversations (connection_id) WHERE kind = 'direct';

CREATE TABLE IF NOT EXISTS conversation_members (
    conversation_id uuid NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    student_id      uuid NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    last_read_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (conversation_id, student_id)
);
CREATE INDEX IF NOT EXISTS idx_conversation_members_student ON conversation_members (student_id, conversation_id);

CREATE TABLE IF NOT EXISTS messages (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id uuid NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    sender_id       uuid NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    body            text NOT NULL CHECK (length(body) BETWEEN 1 AND 1000),
    created_at      timestamptz NOT NULL DEFAULT now(),
    deleted_at      timestamptz
);
CREATE INDEX IF NOT EXISTS idx_messages_conversation_created ON messages (conversation_id, created_at, id);
CREATE INDEX IF NOT EXISTS idx_messages_sender_created ON messages (sender_id, created_at DESC);

CREATE TABLE IF NOT EXISTS checklists (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    team_id    uuid NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    title      text NOT NULL CHECK (length(btrim(title)) BETWEEN 1 AND 100),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_checklists_team ON checklists (team_id, created_at);

CREATE TABLE IF NOT EXISTS checklist_items (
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
CREATE INDEX IF NOT EXISTS idx_checklist_items_order ON checklist_items (checklist_id, position, created_at);

CREATE TABLE IF NOT EXISTS team_notes (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    team_id    uuid NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    title      text NOT NULL CHECK (length(btrim(title)) BETWEEN 1 AND 100),
    body       text NOT NULL DEFAULT '',
    version    integer NOT NULL DEFAULT 1 CHECK (version > 0),
    updated_by uuid REFERENCES students(id) ON DELETE SET NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_team_notes_team ON team_notes (team_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS team_activity (
    id          bigserial PRIMARY KEY,
    team_id     uuid NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    actor_id    uuid REFERENCES students(id) ON DELETE SET NULL,
    action      text NOT NULL,
    summary     text NOT NULL,
    entity_type text NOT NULL,
    entity_id   uuid,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_team_activity_team ON team_activity (team_id, created_at DESC);

-- Preserve existing teams and accepted connections when upgrading.
INSERT INTO conversations (kind, team_id)
    SELECT 'team', id FROM teams ON CONFLICT (team_id) WHERE kind = 'team' DO NOTHING;
INSERT INTO conversation_members (conversation_id, student_id)
    SELECT c.id, tm.student_id FROM conversations c
    JOIN team_members tm ON tm.team_id = c.team_id WHERE c.kind = 'team'
    ON CONFLICT DO NOTHING;
INSERT INTO conversations (kind, connection_id)
    SELECT 'direct', id FROM connections WHERE status = 'accepted'
    ON CONFLICT (connection_id) WHERE kind = 'direct' DO NOTHING;
INSERT INTO conversation_members (conversation_id, student_id)
    SELECT c.id, u.student_id FROM conversations c
    JOIN connections x ON x.id = c.connection_id
    CROSS JOIN LATERAL (VALUES (x.requester_id), (x.addressee_id)) AS u(student_id)
    WHERE c.kind = 'direct' AND x.status = 'accepted'
    ON CONFLICT DO NOTHING;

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
DROP TRIGGER IF EXISTS trg_team_conversation_created ON teams;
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
DROP TRIGGER IF EXISTS trg_team_conversation_member_added ON team_members;
DROP TRIGGER IF EXISTS trg_team_conversation_member_removed ON team_members;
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
DROP TRIGGER IF EXISTS trg_connection_direct_conversation ON connections;
CREATE TRIGGER trg_connection_direct_conversation
    AFTER INSERT OR UPDATE OF status ON connections
    FOR EACH ROW EXECUTE FUNCTION create_direct_conversation();

ALTER TABLE connections ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversation_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE checklists ENABLE ROW LEVEL SECURITY;
ALTER TABLE checklist_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE team_notes ENABLE ROW LEVEL SECURITY;
ALTER TABLE team_activity ENABLE ROW LEVEL SECURITY;
