// Read a typed alert threshold in either notation: 4321000, 4.321.000, 4,321,000 · 12.5, 12,5, 1.234,50.
// "1.000" dollars could mean one or one thousand, so it is refused instead of guessed.
const grouped=/^\d{1,3}([.,\s'])\d{3}(?:\1\d{3})*$/;
export function thresholdNumber(raw,metric){
 const value=String(raw??'').replace(/[\u00a0\u202f]/g,' ').trim();
 if(/^\d+$/.test(value))return Number(value);
 if(metric==='tokens')return grouped.test(value)?Number(value.replace(/\D/g,'')):NaN;
 const parts=value.match(/^(.*?)([.,])(\d+)$/);
 if(!parts){return grouped.test(value)?Number(value.replace(/\D/g,'')):NaN;}
 const [,whole,mark,decimals]=parts;
 if(/^\d+$/.test(whole))return decimals.length===3&&Number(whole)?NaN:Number(whole+'.'+decimals);
 if(!grouped.test(whole))return NaN;
 const digits=whole.replace(/\D/g,'');
 return whole.includes(mark)?(decimals.length===3&&grouped.test(value)?Number(digits+decimals):NaN):Number(digits+'.'+decimals);
}
// A saved amount as text that reads back to the same number.
export const thresholdText=(limit,metric)=>{const value=String(limit);return metric==='usd'&&/\.\d{3}$/.test(value)?value+'0':value;};
