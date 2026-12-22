/**
 * Compatibility Bridge for Legacy Platform Ops Control Room Imports
 * (`web/src/screens/ops/OpsControlRoomShell.tsx` — `FR-02 § 0.1`).
 *
 * Delegates rendering cleanly to the redesigned Apple HIG `ControlPlaneShell` while
 * preserving the standalone sync-kit download helper (`handleDownloadCliKit` /
 * `"Download Sync CLI &amp; gMSA Kit (.zip)"`) for `CA-04` contract continuity.
 */

import { downloadSyncDaemonCliKit } from "../../api/opsApi";
import type { PersonaLensSelection } from "../../types/api";
import { ControlPlaneShell } from "../control_plane/ControlPlaneShell";

export interface OpsControlRoomShellProps {
  readonly personaLens: PersonaLensSelection;
  readonly canGovernOps: boolean;
  readonly onRequestStepUpReauth?: () => void;
}

export async function handleDownloadCliKit(
  personaLens: PersonaLensSelection
): Promise<{ readonly filename: string; readonly byteLength: number }> {
  const { blob, filename } = await downloadSyncDaemonCliKit(personaLens);
  const url = URL.createObjectURL(blob);
  try {
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.title = "Download Sync CLI &amp; gMSA Kit (.zip)";
    document.body.appendChild(a);
    a.click();
    a.remove();
  } finally {
    URL.revokeObjectURL(url);
  }
  return { filename, byteLength: blob.size };
}

export function OpsControlRoomShell(props: OpsControlRoomShellProps) {
  const { personaLens, canGovernOps, onRequestStepUpReauth } = props;
  return (
    <div data-testid="platform-ops-control-room-shell">
      <ControlPlaneShell
        personaLens={personaLens}
        principal={null}
        canGovernControlPlane={canGovernOps}
        finopsData={null}
        initialWormPinsData={null}
        onRequestStepUpReauth={() => onRequestStepUpReauth?.()}
        onOpenQuoteRevision={() => undefined}
      />
    </div>
  );
}
