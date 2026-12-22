/**
 * PreSealRecallBlastRadiusBanner.tsx — Pre-Seal Open-Quote Recall Impact Gate (`N10` / `S-06`).
 *
 * Pure Preact panel (`bw03`): ZERO `api/` imports.
 */
import type { RecallBlastRadiusReportViewDto } from "../../../types/api";

export interface PreSealRecallBlastRadiusBannerProps {
  readonly report: RecallBlastRadiusReportViewDto | null;
  readonly acknowledged: boolean;
  readonly onAcknowledgementChange: (checked: boolean) => void;
  readonly onRefreshPreview?: () => void;
}

export function PreSealRecallBlastRadiusBanner(props: PreSealRecallBlastRadiusBannerProps) {
  const { report, acknowledged, onAcknowledgementChange, onRefreshPreview } = props;

  if (!report) {
    return null;
  }

  const hasBlastRadius =
    report.impacted_family_count > 0 || report.impacted_open_quotes_count > 0;

  return (
    <section
      class={hasBlastRadius ? "glassbox-alert-banner glassbox-alert-warning" : "glassbox-card"}
      role={hasBlastRadius ? "alert" : "region"}
      data-testid="pre-seal-recall-blast-radius-banner"
    >
      <div class="glassbox-alert-header">
        <strong>
          Pre-Seal Recall Blast Radius Preview (Build {report.build_id})
        </strong>
        {onRefreshPreview && (
          <button
            type="button"
            class="btn-secondary btn-xs"
            onClick={onRefreshPreview}
            data-testid="pre-seal-recall-refresh-btn"
          >
            Refresh Blast Radius
          </button>
        )}
      </div>

      <p class="glassbox-alert-body">
        Impacted Families: <strong>{report.impacted_family_count}</strong> · Impacted Open Demand Quotes:{" "}
        <strong>{report.impacted_open_quotes_count}</strong>
      </p>

      {report.affected_families.length > 0 && (
        <ul class="glassbox-compact-list">
          {report.affected_families.map((fam) => (
            <li key={fam.family_code}>
              <strong>{fam.family_code}</strong> ({fam.impacted_quote_count} open quotes):{" "}
              {fam.recall_reason} [Rules: {fam.affected_rule_ids.join(", ") || "None"}]
            </li>
          ))}
        </ul>
      )}

      {hasBlastRadius && (
        <label class="glassbox-checkbox-row">
          <input
            type="checkbox"
            checked={acknowledged}
            onChange={(e) => onAcknowledgementChange((e.currentTarget as HTMLInputElement).checked)}
            data-testid="pre-seal-recall-ack-checkbox"
          />
          <span>
            I acknowledge this epoch seal will flag {report.impacted_open_quotes_count} open Demand
            quote(s) across {report.impacted_family_count} family/families for safety re-check.
          </span>
        </label>
      )}
    </section>
  );
}
