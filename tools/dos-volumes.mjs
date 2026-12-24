// Try the complete kit first. Prefer a swap at the frontend boundary,
// then pack whole units in order. Measure each candidate with its actual
// batch file, including a possible final disk containing only link tools.
export function planVolumes(frontend,backend,layout,fits,separateLink=false) {
    const ids = [...frontend,...backend];
    const volumes = [];
    let start = 0;
    for (;;) {
        const final = layout(ids.slice(start),volumes.length,true);
        if ((!separateLink || start===ids.length) && fits(final)) return [...volumes,final];
        if (start===ids.length) throw Error('Link tools exceed one system volume');
        let end = !separateLink && start<frontend.length ? frontend.length : ids.length;
        for (;;) {
            const disk = layout(ids.slice(start,end),volumes.length,false);
            if (fits(disk)) {
                volumes.push(disk);
                start = end;
                break;
            }
            if (--end===start) throw Error(ids[start]+'.TW exceeds one system volume');
        }
    }
}
