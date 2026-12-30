import {readFileSync} from 'node:fs';
import {createPlaceholderContext,replaceWithPlaceholders,incrementAndGenerate,restorePlaceholders} from '../../../../no02-lab/pasteguard/src/masking/context.ts';
import {generatePlaceholder,PII_PLACEHOLDER_FORMAT} from '../../../../no02-lab/pasteguard/src/masking/placeholders.ts';
import {resolveConflicts} from '../../../../no02-lab/pasteguard/src/masking/conflict-resolver.ts';
const {text,spans}=JSON.parse(readFileSync(0,'utf8'));
const ctx=createPlaceholderContext();
const msg=replaceWithPlaceholders(text,spans,ctx,x=>x.entity_type,(t,c)=>incrementAndGenerate(t,c,(k,n)=>generatePlaceholder(PII_PLACEHOLDER_FORMAT,k,n)),resolveConflicts);
process.stdout.write(JSON.stringify([JSON.stringify({messages:[{role:'user',content:msg}]}),restorePlaceholders(msg,ctx)===text]));
