// Lab policy prototype. Inputs are fixtures, not proof. No write client.
export function decide(p) {
  const hold=(reason)=>({state:"HOLD",reason,write_authorized:false});
  if(p?.schema!==1) return hold("BAD_SCHEMA");
  if(p.compute==="unavailable") return hold("NEED_AUTHORIZED_ISOLATED_EXECUTOR");
  if(p.compute!=="completed") return hold("COMPUTE_NOT_VERIFIED");
  if(p.native_artifact_required!==false) return hold("NATIVE_ARTIFACT_REQUIRED_OR_UNKNOWN");
  if(p.route==="fallback" && p.github_artifact_status!=="quota_exhausted_confirmed") return hold("QUOTA_FAILURE_NOT_CONFIRMED");
  if(p.route!=="fallback" && p.route!=="primary_pilot") return hold("ROUTE_NOT_APPROVED");
  if(p.observed_private!==true || p.project_enrolled!==true) return hold("PRIVATE_DESTINATION_OR_ENROLLMENT_MISSING");
  if(p.telemetry_complete!==true || !Number.isInteger(p.age_seconds) || p.age_seconds<0 || p.age_seconds>3600 || p.budget_usd!==0) return hold("BUDGET_NOT_VERIFIED");
  if(p.measurement_from_original_job!==true || !Array.isArray(p.sizes) || p.sizes.length!==2 || !p.sizes.every(n=>Number.isSafeInteger(n)&&n>0) || !Number.isSafeInteger(p.sizes[0]+p.sizes[1])) return hold("PAIR_NOT_MEASURED");
  return {state:"CANDIDATE_FOR_ATOMIC_RESERVATION",bytes:p.sizes[0]+p.sizes[1],write_authorized:false};
}

const base={"schema":1,"compute":"completed","native_artifact_required":false,"route":"primary_pilot","github_artifact_status":"not_attempted","observed_private":true,"project_enrolled":true,"telemetry_complete":true,"age_seconds":60,"budget_usd":0,"measurement_from_original_job":true,"sizes":[120,220]};
const cases=[[{},"CANDIDATE_FOR_ATOMIC_RESERVATION"],[{"compute":"unavailable"},"NEED_AUTHORIZED_ISOLATED_EXECUTOR"],[{"route":"fallback"},"QUOTA_FAILURE_NOT_CONFIRMED"],[{"route":"fallback","github_artifact_status":"quota_exhausted_confirmed"},"CANDIDATE_FOR_ATOMIC_RESERVATION"],[{"native_artifact_required":true},"NATIVE_ARTIFACT_REQUIRED_OR_UNKNOWN"],[{"observed_private":false},"PRIVATE_DESTINATION_OR_ENROLLMENT_MISSING"],[{"age_seconds":3601},"BUDGET_NOT_VERIFIED"],[{"ages":0,"telemetry_complete":false},"BUDGET_NOT_VERIFIED"],[{"sizes":[120]},"PAIR_NOT_MEASURED"],[{"measurement_from_original_job":false},"PAIR_NOT_MEASURED"]];
for (const [delta,expect] of cases) {
  const r=decide({...base,...delta});
  if (r.write_authorized!==false || (r.reason??r.state)!==expect) throw Error(expect);
}
