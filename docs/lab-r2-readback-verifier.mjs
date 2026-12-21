/* SuperTicket lab only. Producer metadata and reader observations are fixtures until their authenticated provenance and private destination are verified. Never use this module as a write gate or authorization. */
// Lab: validate two independently measured readbacks. No R2 I/O or authorization.
export function reconcile(m, readings) {
  const bad = (reason) => ({state:"HOLD",reason,production_authorized:false});
  if (!/^[a-f0-9]{40}$/.test(m?.sha ?? "") || !/^\d+$/.test(String(m?.run ?? "")) ||
      !Number.isSafeInteger(m?.attempt) || m.attempt < 1 ||
      !/^[a-z0-9-]{3,63}$/.test(m?.bucket ?? "")) return bad("IDENTITY");
  if (!Array.isArray(m.objects) || !Array.isArray(readings) || m.objects.length!==2 || readings.length!==2)
    return bad("INCOMPLETE_PAIR");
  for (const kind of ["panel","api"]) {
    const list=m.objects.filter(x=>x?.kind===kind), observations=readings.filter(x=>x?.kind===kind);
    if (list.length!==1 || observations.length!==1) return bad("PAIR_ROLE");
    const [w]=list,[r]=observations;
    if (!/^[a-f0-9]{64}$/.test(w.sha256??"") || !Number.isSafeInteger(w.bytes) || w.bytes<=0 ||
       w.key!==`superticket/${m.sha}/${m.run}-${m.attempt}/${kind}-${w.sha256}.tar.gz`) return bad("MANIFEST");
    if (r.bucket!==m.bucket || r.key!==w.key || r.sha256!==w.sha256 || r.bytes!==w.bytes ||
        r.method!=="GET_FULL_OBJECT" || r.observer!=="distinct_readback_job") return bad("UNVERIFIED_READBACK");
  }
  if (m.objects[0].sha256===m.objects[1].sha256) return bad("SAME_IMAGE");
  return {state:"LAB_READBACK_MATCH",production_authorized:false};
}
