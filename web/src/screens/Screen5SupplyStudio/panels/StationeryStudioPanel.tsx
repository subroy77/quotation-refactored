/**
 * Props-Pure Corporate Stationery Panel Wrapper (`web/src/screens/Screen5SupplyStudio/panels/StationeryStudioPanel.tsx`).
 *
 * Wraps `Screen5BStationeryStudio` cleanly inside `Screen5SupplyStudio/panels/` with explicit
 * `StationeryStudioApiActions` callback injection so the entire transitive panel closure has
 * zero `api/client` imports (`AP-16` / `FG-15` / `CA-09.5` / `F3=A`).
 */

import type { PersonaLensSelection, StationeryStudioApiActions } from "../../../types/api";
import { Screen5BStationeryStudio } from "../../Screen5BStationeryStudio";

export interface StationeryStudioPanelProps {
  personaLens: PersonaLensSelection;
  canCurateTemplates: boolean;
  canSafetyApprove: boolean;
  apiActions: StationeryStudioApiActions;
}

export function StationeryStudioPanel(props: StationeryStudioPanelProps) {
  return (
    <Screen5BStationeryStudio
      personaLens={props.personaLens}
      canCurateTemplates={props.canCurateTemplates}
      canSafetyApprove={props.canSafetyApprove}
      apiActions={props.apiActions}
    />
  );
}
