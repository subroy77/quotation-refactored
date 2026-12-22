-- Adds two read-audit action codes so PO reconciliation and buyer-evidence page reads are no
-- longer recorded as REPLAY_AUDIT_VERIFIED / OFFER_EXPORT_DOWNLOADED:
--   PO_RECONCILIATION_RECORDED, BUYER_EVIDENCE_PAGE_READ
--
-- The existing CHECK on demand_read_audit_events.action_code is located by its definition, not
-- by name, and rebuilt from the codes it already allows plus the two new ones, so nothing that
-- is valid today becomes invalid. Existing rows are not rewritten. Safe to re-run.
DO $$
DECLARE
    new_codes   CONSTANT text[] := ARRAY['PO_RECONCILIATION_RECORDED', 'BUYER_EVIDENCE_PAGE_READ'];
    con         record;
    found_check boolean := false;
    allowed     text[];
    col_type    regtype;
    code        text;
BEGIN
    IF to_regclass('public.demand_read_audit_events') IS NULL THEN
        RAISE EXCEPTION 'demand_read_audit_events does not exist; apply the earlier migrations first';
    END IF;

    FOR con IN
        SELECT c.conname, pg_get_constraintdef(c.oid) AS def
          FROM pg_constraint c
         WHERE c.conrelid = 'public.demand_read_audit_events'::regclass
           AND c.contype = 'c'
           AND pg_get_constraintdef(c.oid) ILIKE '%action_code%'
           AND pg_get_constraintdef(c.oid) LIKE '%OFFER_EXPORT_DOWNLOADED%'
    LOOP
        found_check := true;
        SELECT array_agg(DISTINCT m[1] ORDER BY m[1])
          INTO allowed
          FROM regexp_matches(con.def, '\m([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)\M', 'g') AS m;

        IF allowed IS NULL OR NOT allowed @> ARRAY['OFFER_EXPORT_DOWNLOADED'] THEN
            RAISE EXCEPTION 'Could not read the allowed action codes from constraint %: %', con.conname, con.def;
        END IF;
        CONTINUE WHEN allowed @> new_codes;

        SELECT array_agg(DISTINCT v ORDER BY v) INTO allowed FROM unnest(allowed || new_codes) AS v;

        EXECUTE format('ALTER TABLE public.demand_read_audit_events DROP CONSTRAINT %I', con.conname);
        EXECUTE format(
            'ALTER TABLE public.demand_read_audit_events ADD CONSTRAINT %I CHECK (action_code = ANY (%L::text[]))',
            con.conname,
            allowed
        );
    END LOOP;

    IF NOT found_check THEN
        SELECT a.atttypid::regtype
          INTO col_type
          FROM pg_attribute a
         WHERE a.attrelid = 'public.demand_read_audit_events'::regclass
           AND a.attname = 'action_code'
           AND NOT a.attisdropped;

        IF col_type IS NULL THEN
            RAISE EXCEPTION 'demand_read_audit_events.action_code does not exist';
        ELSIF EXISTS (SELECT 1 FROM pg_type t WHERE t.oid = col_type AND t.typtype = 'e') THEN
            FOREACH code IN ARRAY new_codes LOOP
                EXECUTE format('ALTER TYPE %s ADD VALUE IF NOT EXISTS %L', col_type, code);
            END LOOP;
        ELSE
            RAISE EXCEPTION
                'No CHECK constraint listing action codes was found on demand_read_audit_events (column type %). Add the new codes by hand.',
                col_type;
        END IF;
    END IF;
END
$$;
