// Mark the intended byte range independently of either compiler host.
// Adjacent markers specify an insertion at EOF.
const body = 'export fn run(n:i32)->i32{';
module.exports = [
    [9, 'export |nope| main()', "expected 'fn'"],
    [9, 'export fn run()-|x|', "expected '>'"],
    [9, 'fn f()->(i32,|Bad|){', 'unknown type Bad'],
    [24, 'struct P{x:|Missing|}', 'unknown type Missing'],
    [24, 'const X:|Missing|=4', 'unknown type Missing'],
    [24, 'const X=sizeof(|Missing|)', 'unknown type Missing'],
    [24, 'struct P{x:i32} const X=offsetof(P,|missing|)', 'P has no field missing'],
    [29, 'memory 7 |4|'],
    [29, 'memory |65537|'],
    [29, 'memory |2147483648| 0'],
    [25, 'const A:[|0|]i32=[]'],
    [31, 'export fn f(x:|[]|u8)->i32{return 1}'],
    [22, 'import |""|'],
    [22, 'import "broken||'],
    [23, 'import "lib" "a.b" fn f()->i32 import "lib" "|a.b|" fn g()->i32'],
    [24, 'const X:i8=|-2147483648|'],
    [4, 'const X=|18446744073709551616u64|'],
    [4, 'const X=|0xBADsuffix|'],
    [4, "const X='|\\xG1|'"],
    [4, "const X='|\\q|'"],
    [4, "const X='|\\x|"],
    [7, 'const X=1<2|<=|3'],
    [4, 'const X=1+9|/|(2-2)'],
    [4, 'const X=5i64|%|0i64'],
    [4, 'const X=|div_u|(3,0)'],
    [9, body+'for i |from| 1..2 {} return 1}', "expected 'in'"],
    [9, body+'for i in 1 to 2 |{|} return 1}', "expected '..'"],
    [13, body+'|break|}'],
    [13, body+'|continue|}'],
    [12, body+'const fixed=3 |fixed|=4}'],
    [7, body+'return n<3|!=|5}'],
    [7, body+'return n+3 < 5 |>=| 9}'],
    [2, body+'return (n+1|}|', "expected ')'"],
    [2, body+'return (n+1||', "expected ')'"],
    [4, body+'return |0x|}'],
    [4, body+'return |123abc|}'],
    [4, body+'return |2147483648|}'],
    [1, body+'return 1 + |)|}']
].map(([status,marked,message])=>{
    const [before,token,after] = marked.split('|');
    const prefix = '// '+'x'.repeat(81)+'\r\n\t';
    return {status,message,source:Buffer.from(prefix+before+token+after),
        offset:prefix.length+before.length,column:before.length+2,length:token.length};
});
