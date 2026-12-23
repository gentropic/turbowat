const {build,compileUnit,read} = require('../../compiler');
const {link} = require('../../compiler/link');

function units(modules=build()) {
    const unit = name=>compileUnit(name,read('../examples/abi/'+name+'.tw'),modules);
    return {client:unit('client'),geometry:unit('geometry')};
}

if (require.main===module) {
    const {client} = link(units());
    console.log(client.run(5));
}
module.exports = {units};
