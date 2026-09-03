export default function PatientShell({ children, className = "" }) {
  return (
    <div className="min-h-[100dvh] bg-ink flex justify-center">
      <div
        className={`w-full max-w-[430px] min-h-[100dvh] flex flex-col relative ${className}`}
        style={{ paddingTop: "env(safe-area-inset-top)", paddingBottom: "env(safe-area-inset-bottom)" }}
      >
        {children}
      </div>
    </div>
  );
}
