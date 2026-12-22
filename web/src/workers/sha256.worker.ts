/**
 * Dedicated Off-Main-Thread Hybrid `SHA-256` Web Worker (`web/src/workers/sha256.worker.ts` — Q-S1P-17).
 * Uses native `SubtleCrypto` (`<= 16 MiB`) and `4 MiB` `file.slice()` `PureTsSha256Incremental` (`> 16 MiB`).
 */

import { computeFileSha256HybridHex } from "../utils/supplyFolderPreflight";

export interface WorkerHashRequestMessage {
  id: number;
  file: File;
}

export type WorkerHashResponseMessage =
  | { id: number; ok: true; sha256Hex: string }
  | { id: number; ok: false; error: string };

interface DedicatedHashWorkerScope {
  onmessage: ((ev: MessageEvent<WorkerHashRequestMessage>) => void) | null;
  postMessage(message: WorkerHashResponseMessage): void;
}

const workerScope = self as unknown as DedicatedHashWorkerScope;

workerScope.onmessage = (ev: MessageEvent<WorkerHashRequestMessage>): void => {
  const { id, file } = ev.data;
  computeFileSha256HybridHex(file)
    .then((sha256Hex) => {
      workerScope.postMessage({ id, ok: true, sha256Hex });
    })
    .catch((err: unknown) => {
      workerScope.postMessage({
        id,
        ok: false,
        error: err instanceof Error ? err.message : String(err),
      });
    });
};
