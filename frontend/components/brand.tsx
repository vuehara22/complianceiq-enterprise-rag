import { ShieldCheck } from "lucide-react";
import Link from "next/link";

export function Brand() {
  return <Link href="/" className="brand" aria-label="ComplianceIQ home">
    <span className="brand-mark"><ShieldCheck size={20} strokeWidth={2.2} /></span>
    <span>Compliance<span className="brand-iq">IQ</span></span>
  </Link>;
}
