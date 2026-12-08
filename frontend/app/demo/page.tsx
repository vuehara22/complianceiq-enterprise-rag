import { Suspense } from "react";
import { Workspace } from "../../components/workspace";

export default function Demo() {
  return <Suspense fallback={<main className="workspace-loading">Loading workspace…</main>}><Workspace /></Suspense>;
}
