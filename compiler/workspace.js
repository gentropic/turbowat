function recordStore(stats) {
    // Allocate each column independently in pages. Missing cells read zero.
    if (stats) Object.assign(stats,{recordBytes:0,recordReads:0,recordWrites:0});
    const columns = new Map();
    let selected = 0;
    return function access(p,b) {
        if (p===-3) {
            if (b<0) throw Error('Invalid record row');
            selected = b;
        } else if (p<0) {
            const col = (-p-4)>>>2, row = p&1 ? selected : b;
            if (row<0) throw Error('Invalid record row');
            const key = row>>>8;
            let pages = columns.get(col);
            if (!(p&1)) {
                if (stats) stats.recordReads++;
                return pages?.get(key)?.[row&255] ?? 0;
            }
            if (stats) stats.recordWrites++;
            if (!pages) columns.set(col,pages=new Map());
            let page = pages.get(key);
            if (!page) {
                pages.set(key,page=new Int32Array(256));
                if (stats) stats.recordBytes += page.byteLength;
            }
            page[row&255] = b;
        }
        return 0;
    };
}

// Body patches use absolute positions including the 32-byte driver
// header. Keep old pages stable when the spool grows. Validation needs
// a contiguous artifact, so assemble exactly once at publication.
function outputStore(bytes,stats) {
    const prefix = [], pages = [];
    let flushed = 0, used = 0;
    function write(p,b) {
        if (p===-1) {
            if (b<0 || b>1280) throw Error('Invalid prefix');
            prefix.push(Buffer.from(bytes.subarray(32,32+b)));
            flushed += b;
            return 0;
        }
        const offset = p-32;
        if (offset<0 || offset>used) throw Error('Invalid patch');
        const page = offset>>>12;
        if (!pages[page]) pages.push(Buffer.alloc(4096));
        pages[page][offset&4095] = b;
        if (offset===used) used++;
        return 0;
    }
    function finish(n) {
        const tail = n-used-flushed;
        if (tail<0 || tail>1280) throw Error('Invalid output');
        if (stats) Object.assign(stats,{bodyBytes:used,bodyCapacity:pages.length*4096,
            prefixCopies:flushed,artifactBytes:n,workspaceBytes:bytes.length});
        return Buffer.concat([...prefix,bytes.subarray(32,32+tail),...pages],n);
    }
    return {write,finish};
}

// Read the retained frontend records through one typed projection.
// Source signatures and physical ABI slots have different index spaces.
// Only the workspace adapter needs to know how they share columns.
function metadata(bytes,get,input,base) {
    const frames = bytes.readUInt32LE(28);
    const functions = bytes.readUInt32LE(924);
    const imports = bytes.readUInt32LE(1280);
    const arrays = bytes.readUInt32LE(936);
    function name(row,col) {
        const start = get(row,col)-base, length = get(row,col+4);
        if (start+base>=1400 && start+base<1432) return bytes.toString('ascii',start+base,start+base+length);
        if (start<0 || length<=0 || start+length>input.length) throw Error('Invalid name span');
        return input.toString('ascii',start,start+length);
    }
    function signature(i) {
        const mode = get(i,32);
        const area = i<imports ? mode!==0 && mode!==10 : mode===2 || (!mode && frames && get(i,40));
        const first = i ? get(i-1,120) : 0, end = get(i,120);
        const result = i<imports ? (mode===10 ? 1 : mode!==0 ? ~mode : 0) : get(i,36);
        return {name:name(i,20),physical:get(i,28),first,end,result,
            form:area?'area32':'direct32',hiddenFrame:!!frames && !area && i>=imports && !mode};
    }
    // Keep the compact [] form. Nonempty aggregates carry a flat
    // preorder stream of child counts and scalar words, as in TWMAKE.
    function defaultValue(root) {
        const type = get(root,64), value = get(root,68);
        if (type<=0) return type< -7 ? {words:[value,get(root,112)]} : value;
        if (!value) return [];
        const words = [], pending = [[root,root+1]];
        while (pending.length) {
            let [row,end] = pending.pop();
            while (row<end) {
                const t = get(row,64), v = get(row,68);
                if (t>0 && v) {
                    const index = 0x7fffffff-t;
                    const count = index<arrays ? get(2*index+1,96) :
                        get(t,72)===7 ? 1+Number(get(t+1+get(v,68),64)!==-1) : get(t,64);
                    words.push(count);
                    if (row+1<end) pending.push([row+1,end]);
                    row = v;
                    end = row+count;
                } else {
                    words.push(v);
                    if (t< -7) words.push(get(row,72));
                    row++;
                }
            }
        }
        return {words};
    }
    function parameter(i) {
        const row = get(i,124), source = {name:name(row,56)};
        if (get(row,72)&2) source.keywordOnly = true;
        if (get(row,72)&1) source.default = defaultValue(row);
        return {source,type:get(row,64)};
    }
    function shape(id) {
        if (id===1) return {kind:'void'};
        if (!id) return {kind:'i32'};
        if (id<=-2 && id>=-9) return {kind:['u32','u8','u16','i8','i16','bool','i64','u64'][-2-id]};
        const row = 0x7fffffff-id;
        if (row>=0 && row<arrays) return {kind:'array',element:get(2*row,96),count:get(2*row+1,96)};
        if (id<3 || id>=bytes.readUInt32LE(932)) throw Error('Unknown shape '+id);
        const count = get(id,64);
        if (get(id,56)===-1) return {kind:'results',items:Array.from({length:count},(_,i)=>get(id+1+i,64))};
        const fields = [];
        for (let i=id+1;i<=id+count;i++) fields.push([name(i,56),get(i,64)]);
        return {kind:get(id,72)===7?'enum':'record',name:name(id,56),fields};
    }
    return {frames,functions,signature,parameter,shape};
}

module.exports = {recordStore,outputStore,metadata};
