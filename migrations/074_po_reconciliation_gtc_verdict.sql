-- 074: allow the PO reconciliation verdict REJECTED_PO_GTC_CLAUSE_MISALIGNED (KER-20).
--
-- The verdict is written to public.demand_po_reconciliations. This migration widens whatever
-- restricts that column's values, and does nothing where there is no restriction:
--   * a CHECK constraint on the table that lists the existing verdicts, or
--   * an enum type that holds the existing verdicts.
-- Safe to run more than once. Apply before deploying code that can return the new verdict.

DO $migration$
DECLARE
    c            record;
    old_def      text;
    new_def      text;
    anchor       constant text := 'REJECTED_WAIVER_STRIPPED_BY_PO';
    new_verdict  constant text := 'REJECTED_PO_GTC_CLAUSE_MISALIGNED';
BEGIN
    IF to_regclass('public.demand_po_reconciliations') IS NULL THEN
        RAISE NOTICE '074: public.demand_po_reconciliations not found; nothing to do';
        RETURN;
    END IF;

    -- 1. CHECK constraints on the table that list the existing verdicts.
    FOR c IN
        SELECT con.conname, pg_get_constraintdef(con.oid) AS def
          FROM pg_constraint con
         WHERE con.conrelid = 'public.demand_po_reconciliations'::regclass
           AND con.contype = 'c'
           AND position(quote_literal(anchor) IN pg_get_constraintdef(con.oid)) > 0
    LOOP
        old_def := c.def;
        IF position(quote_literal(new_verdict) IN old_def) > 0 THEN
            CONTINUE;
        END IF;
        -- Insert the new value right after the anchor value, repeating the anchor's own cast
        -- (for example ::text or ::character varying) so the list stays well-typed.
        new_def := regexp_replace(
            old_def,
            '(' || quote_literal(anchor) || ')((::[a-z ]+)?)',
            '\1\2, ' || quote_literal(new_verdict) || '\2'
        );
        IF new_def = old_def THEN
            RAISE EXCEPTION '074: could not rewrite constraint % on demand_po_reconciliations', c.conname;
        END IF;
        EXECUTE format('ALTER TABLE public.demand_po_reconciliations DROP CONSTRAINT %I', c.conname);
        EXECUTE format('ALTER TABLE public.demand_po_reconciliations ADD CONSTRAINT %I %s', c.conname, new_def);
        RAISE NOTICE '074: widened constraint %', c.conname;
    END LOOP;

    -- 2. Enum types that hold the existing verdicts.
    FOR c IN
        SELECT t.oid::regtype::text AS type_name
          FROM pg_type t
          JOIN pg_enum e ON e.enumtypid = t.oid
         WHERE e.enumlabel = anchor
           AND NOT EXISTS (
               SELECT 1 FROM pg_enum e2 WHERE e2.enumtypid = t.oid AND e2.enumlabel = new_verdict
           )
    LOOP
        EXECUTE format('ALTER TYPE %s ADD VALUE %L', c.type_name, new_verdict);
        RAISE NOTICE '074: added value to enum type %', c.type_name;
    END LOOP;
END
$migration$;
