-- Papel da aplicação (senha apenas de desenvolvimento).
DO $$ BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'ref04_app') THEN
        CREATE ROLE ref04_app LOGIN PASSWORD 'ref04';
    END IF;
END $$;
