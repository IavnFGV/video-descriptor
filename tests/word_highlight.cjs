// Matching of displayed text to recognised words (word-highlight.js), without a browser.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../video_descriptor/assets/word-highlight.js'),'utf8');
function load(api){
  const listeners=[],node={addEventListener:type=>listeners.push(type)};
  const window={},context={window,document:{...node,getElementById:()=>node},MutationObserver:class{observe(){}},...api};
  vm.runInNewContext(source,context);return {window,listeners};
}
const registry=new Map(),api={Highlight:class{clear(){}add(){}},CSS:{highlights:registry}};
const {window}=load(api),align=(shown,spoken)=>[...window.wordHighlight.align(shown,spoken)].map(pair=>[...pair]);
assert.equal(registry.get('vd-word').priority,-1);
// Untouched text, and edits of case, punctuation or ё only.
assert.deepEqual(align('Ёлка, да да.','елка да да'),[[0,0],[1,1],[2,2]]);
// A replaced and an added word are skipped, the rest keeps its own spoken word.
assert.deepEqual(align('мы тихо пришли домой вчера','мы громко пришли домой'),[[0,0],[2,2],[3,3]]);
// A deleted repeat leaves two possible spoken words: neither is chosen.
assert.deepEqual(align('да нет конечно','да да нет конечно'),[[1,2],[2,3]]);
// Swapped words cannot both keep their order, so neither is certain.
assert.deepEqual(align('раз два','два раз'),[]);
// Rewritten text with a chance common word, empty text, and an oversized comparison.
assert.deepEqual(align('совсем другой текст и точка','мы пришли и ушли'),[]);
assert.deepEqual(align('','слово'),[]);
assert.deepEqual(align('а '.repeat(1000)+'б','а '.repeat(1000)),[]);
// Without the Highlight API nothing is registered or listened to.
const silent=load({});
assert.equal(silent.window.wordHighlight,undefined);assert.deepEqual(silent.listeners,[]);
console.log('word highlight matching: ok');
