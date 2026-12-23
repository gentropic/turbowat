const {build,compileUnit,read} = require('../../compiler');
const {link} = require('../../compiler/link');

const modules = build();
const PAIR = compileUnit('PAIR',read('../examples/direct/pair.tw'),modules);
const MAIN = compileUnit('MAIN',read('../examples/direct/main.tw'),modules);
console.log(link({PAIR,MAIN}).MAIN.run(40));
