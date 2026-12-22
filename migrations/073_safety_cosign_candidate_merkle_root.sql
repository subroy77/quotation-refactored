-- Binds a safety co-sign to the candidate it approved (UC-02).
--
-- supply_epoch_safety_cosigns gains the Merkle root of the build as it stood when the safety
-- approver co-signed. The seal accepts a co-sign only while the build still has that root.
-- Rows written before this migration keep NULL here and no longer count: the build they
-- approved cannot be identified, so it has to be co-signed again. Safe to re-run.
DO $$
BEGIN
    IF to_regclass('public.supply_epoch_safety_cosigns') IS NULL THEN
        RAISE EXCEPTION 'supply_epoch_safety_cosigns does not exist; apply the earlier migrations first';
    END IF;

    ALTER TABLE public.supply_epoch_safety_cosigns
        ADD COLUMN IF NOT EXISTS candidate_merkle_root_sha256 CHAR(64);

    IF NOT EXISTS (
        SELECT 1
          FROM pg_constraint
         WHERE conrelid = 'public.supply_epoch_safety_cosigns'::regclass
           AND conname = 'supply_epoch_safety_cosigns_candidate_merkle_root_hex'
    ) THEN
        ALTER TABLE public.supply_epoch_safety_cosigns
            ADD CONSTRAINT supply_epoch_safety_cosigns_candidate_merkle_root_hex
            CHECK (candidate_merkle_root_sha256 IS NULL OR candidate_merkle_root_sha256 ~ '^[0-9a-f]{64}$');
    END IF;
END
$$;
