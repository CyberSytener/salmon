import { registerHooks } from 'node:module';
registerHooks({resolve(specifier,ctx,next){return next(specifier==='../masking/placeholders'?specifier+'.ts':specifier,ctx)}})
