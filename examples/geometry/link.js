const {build,compile,read} = require('../../compiler');
const {link} = require('../../compiler/link');

const point = {name:'geometry.Point',fields:[['x','i32'],['y','i32']]};
const move = {params:[point,'i32'],result:point};

function units() {
    const modules = build();
    const unit = name=>compile(read('../examples/geometry/'+name+'.tw'),modules);
    return {
        main:{wasm:unit('main'),imports:{geometry:{move}}},
        geometry:{wasm:unit('geometry'),scratch:[0,16],exports:{move}}
    };
}

if (require.main===module) console.log(link(units()).main.run(18));
module.exports = {units};
