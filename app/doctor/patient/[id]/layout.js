import ConsoleShell from "@/components/ConsoleShell";
import PatientRail from "@/components/PatientRail";
import AskDock from "@/components/AskDock";
import { getPatient, patients } from "@/lib/data";

export function generateStaticParams() {
  return patients.map((p) => ({ id: p.id }));
}

export default function PatientLayout({ children, params }) {
  const patient = getPatient(params.id);
  return (
    <ConsoleShell patient={patient} rail={<PatientRail patient={patient} />} dock={<AskDock />} dockTitle="Ask the record">
      {children}
    </ConsoleShell>
  );
}
