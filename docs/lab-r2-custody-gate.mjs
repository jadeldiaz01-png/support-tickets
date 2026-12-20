// Lab fixtures only. The observer field is not authentication. No R2 client or permissions.
export function decide(p) {
  const hold=(reason)=>({state:"HOLD",reason,write_authorized:false});
  if(p?.schema!==2) return hold("BAD_SCHEMA");
  if(p.compute==="unavailable") return hold("NEED_AUTHORIZED_ISOLATED_EXECUTOR");
  if(p.compute!=="completed") return hold("COMPUTE_NOT_VERIFIED");
  if(p.route!=="fallback") return hold("ONLY_STORAGE_FALLBACK");
  if(p.native_artifact_required!==false) return hold("NATIVE_ARTIFACT_REQUIRED_OR_UNKNOWN");
  const t=p.target, q=p.github_observation;
  if(!t || !/^[a-f0-9]{40}$/.test(t.sha??"") || !Number.isSafeInteger(t.repo_id) ||
      !Number.isSafeInteger(t.run_id) || t.run_id<=0 || !Number.isSafeInteger(t.attempt) ||
      t.attempt<=0 || typeof t.workflow!=="string" || !t.workflow.startsWith(".github/workflows/")) return hold("BAD_TARGET");
  if(q?.state!=="owner_artifact_storage_blocked" || q.observer!=="trusted_github_storage_observer") return hold("QUOTA_FAILURE_NOT_CONFIRMED");
  if(!Number.isInteger(q.age_seconds)||q.age_seconds<0||q.age_seconds>900) return hold("QUOTA_OBSERVATION_STALE");
  if(!["sha","repo_id","run_id","attempt","workflow"].every(k=>q.target?.[k]===t[k])) return hold("QUOTA_OBSERVATION_NOT_BOUND");
  if(p.verified_private!==true || p.project_enrolled!==true) return hold("PRIVATE_DESTINATION_OR_ENROLLMENT_MISSING");
  if(p.telemetry_complete!==true || !Number.isInteger(p.telemetry_age_seconds) ||
      p.telemetry_age_seconds<0 || p.telemetry_age_seconds>3600 || p.budget_usd!==0) return hold("BUDGET_NOT_VERIFIED");
  if(p.runner_alive!==true || !["sha","run_id","attempt"].every(k=>p.sealed_pair?.[k]===t[k])) return hold("ORIGINAL_PAIR_UNAVAILABLE");
  const rows=p.sealed_pair.images;
  if(!Array.isArray(rows)||rows.length!==2||rows[0]?.kind!=="panel"||rows[1]?.kind!=="api"||
      !rows.every(x=>Number.isSafeInteger(x.bytes)&&x.bytes>0&&/^[a-f0-9]{64}$/.test(x.sha256??""))||
      rows[0].sha256===rows[1].sha256||!Number.isSafeInteger(rows[0].bytes+rows[1].bytes)) return hold("PAIR_NOT_MEASURED");
  return {state:"CANDIDATE_FOR_ATOMIC_RESERVATION",bytes:rows[0].bytes+rows[1].bytes,write_authorized:false};
}
const base={"schema":2,"route":"fallback","compute":"completed","native_artifact_required":false,"target":{"sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","repo_id":1,"run_id":2,"attempt":1,"workflow":".github/workflows/example.yml"},"verified_private":true,"project_enrolled":true,"telemetry_complete":true,"telemetry_age_seconds":60,"budget_usd":0,"runner_alive":true,"github_observation":{"state":"owner_artifact_storage_blocked","observer":"trusted_github_storage_observer","target":{"sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","repo_id":1,"run_id":2,"attempt":1,"workflow":".github/workflows/example.yml"},"age_seconds":100},"sealed_pair":{"sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","run_id":2,"attempt":1,"images":[{"kind":"panel","bytes":120,"sha256":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"},{"kind":"api","bytes":220,"sha256":"cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"}]}};
const cases=[[{},"CANDIDATE_FOR_ATOMIC_RESERVATION"],[{"route":"primary_pilot"},"ONLY_STORAGE_FALLBACK"],[{"compute":"unavailable"},"NEED_AUTHORIZED_ISOLATED_EXECUTOR"],[{"runner_alive":false},"ORIGINAL_PAIR_UNAVAILABLE"],[{"native_artifact_required":true},"NATIVE_ARTIFACT_REQUIRED_OR_UNKNOWN"],[{"github_observation":{"state":"timeout","observer":"trusted_github_storage_observer","target":{"sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","repo_id":1,"run_id":2,"attempt":1,"workflow":".github/workflows/example.yml"},"age_seconds":100}},"QUOTA_FAILURE_NOT_CONFIRMED"],[{"github_observation":{"state":"owner_artifact_storage_blocked","observer":"producer","target":{"sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","repo_id":1,"run_id":2,"attempt":1,"workflow":".github/workflows/example.yml"},"age_seconds":100}},"QUOTA_FAILURE_NOT_CONFIRMED"],[{"github_observation":{"state":"owner_artifact_storage_blocked","observer":"trusted_github_storage_observer","target":{"sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","repo_id":1,"run_id":2,"attempt":1,"workflow":".github/workflows/example.yml"},"age_seconds":901}},"QUOTA_OBSERVATION_STALE"],[{"github_observation":{"state":"owner_artifact_storage_blocked","observer":"trusted_github_storage_observer","target":{"sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","repo_id":1,"run_id":2,"attempt":2,"workflow":".github/workflows/example.yml"},"age_seconds":100}},"QUOTA_OBSERVATION_NOT_BOUND"],[{"github_observation":{"state":"owner_artifact_storage_blocked","observer":"trusted_github_storage_observer","target":{"sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","repo_id":8,"run_id":2,"attempt":1,"workflow":".github/workflows/example.yml"},"age_seconds":100}},"QUOTA_OBSERVATION_NOT_BOUND"],[{"verified_private":false},"PRIVATE_DESTINATION_OR_ENROLLMENT_MISSING"],[{"telemetry_complete":false},"BUDGET_NOT_VERIFIED"],[{"sealed_pair":{"sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","run_id":2,"attempt":2,"images":[{"kind":"panel","bytes":120,"sha256":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"},{"kind":"api","bytes":220,"sha256":"cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"}]}},"ORIGINAL_PAIR_UNAVAILABLE"],[{"sealed_pair":{"sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","run_id":2,"attempt":1,"images":[{"kind":"panel","bytes":120,"sha256":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}]}},"PAIR_NOT_MEASURED"],[{"sealed_pair":{"sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","run_id":2,"attempt":1,"images":[{"kind":"panel","bytes":120,"sha256":"1111111111111111111111111111111111111111111111111111111111111111"},{"kind":"api","bytes":220,"sha256":"1111111111111111111111111111111111111111111111111111111111111111"}]}},"PAIR_NOT_MEASURED"]];
for (const [delta,expect] of cases) {
 const r=decide({...base,...delta});
 if(r.write_authorized!==false||(r.reason??r.state)!==expect) throw Error(expect);
}
