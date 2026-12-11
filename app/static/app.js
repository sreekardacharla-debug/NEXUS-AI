let specialistAgentCache = [];
let providerUsagePolicies = [];
const $ = id => document.getElementById(id);

const WORKSPACE_COMMANDS = [
 {label:'Overview',detail:'System readiness and workspace status',target:'readinessPanel',symbol:'⌘'},
 {label:'New task',detail:'Send a goal to the automatic router',target:'taskPanel',symbol:'✦'},
 {label:'Multi-agent teams',detail:'Coordinate specialists and approve adaptive follow-ups',target:'orchestratorPanel',symbol:'✳'},
 {label:'Goal workflows',detail:'Plan and execute bounded multi-step work',target:'workflowPanel',symbol:'↗'},
 {label:'Agent council',detail:'Compare contributions and coordinator synthesis',target:'councilPanel',symbol:'♧'},
 {label:'Research lab',detail:'Search, collect sources and validate evidence',target:'researchPanel',symbol:'⌕'},
 {label:'Project workspace',detail:'Inspect project files, builds and repair requests',target:'workspaceDashboard',symbol:'▤'},
 {label:'Project memory',detail:'Review and manage persistent project memory',target:'memoryPanel',symbol:'◉'},
 {label:'Model catalogue',detail:'Browse discovered models and capability profiles',target:'modelsPanel',symbol:'▦'},
 {label:'Providers and API keys',detail:'Connect, discover and manage providers',target:'providersPanel',symbol:'⌁'},
 {label:'Provider usage',detail:'Review measured tokens, reported costs and daily call limits',target:'usagePanel',symbol:'◴'},
 {label:'Benchmarks',detail:'Review model screening and benchmark runs',target:'benchmarkPanel',symbol:'◷'},
 {label:'Operations',detail:'Inspect durable jobs and event timelines',target:'operationsPanel',symbol:'≋'},
 {label:'Workspace tools',detail:'Review approval-gated workspace tool requests',target:'toolsPanel',symbol:'⚒'},
 {label:'Capability map',detail:'See specialist capabilities and model strengths',target:'capabilityMapPanel',symbol:'◈'},
 {label:'Routing preview',detail:'Preview eligible model selection without provider calls',target:'routingPanel',symbol:'⇄'},
 {label:'Deployment readiness',detail:'Inspect configuration-only production checks',target:'readinessPanel',symbol:'✓'}
];
function closeSidebar(){ $('appSidebar')?.classList.remove('open'); $('sidebarScrim')?.classList.remove('show'); }
function toggleSidebar(){ const open=!$('appSidebar')?.classList.contains('open'); $('appSidebar')?.classList.toggle('open',open); $('sidebarScrim')?.classList.toggle('show',open); }
function navigateTo(target){
 const section=$(target);if(!section)return;
 section.scrollIntoView({behavior:'smooth',block:'start'});
 document.querySelectorAll('.nav[data-target]').forEach(button=>button.classList.toggle('active',button.dataset.target===target));
 closeSidebar();closeCommandPalette();
 if(target==='taskPanel')setTimeout(()=>$('prompt')?.focus(),250);
 if(target==='orchestratorPanel')setTimeout(()=>$('orchestratorGoal')?.focus(),250);
 if(target==='usagePanel')loadProviderUsage();
}
function renderCommandResults(query=''){
 const host=$('commandResults');if(!host)return;const q=query.trim().toLowerCase();
 const matches=WORKSPACE_COMMANDS.filter(item=>!q||`${item.label} ${item.detail}`.toLowerCase().includes(q));
 host.innerHTML=matches.map(item=>`<button class="command-result" type="button" data-command-target="${item.target}"><span><b>${esc(item.label)}</b><small>${esc(item.detail)}</small></span><span class="command-symbol">${item.symbol}</span></button>`).join('')||'<div class="empty">No matching workspace destination.</div>'
}
function openCommandPalette(){const panel=$('commandPalette');if(!panel)return;panel.hidden=false;renderCommandResults();$('commandInput').value='';setTimeout(()=>$('commandInput').focus(),20)}
function closeCommandPalette(){const panel=$('commandPalette');if(panel)panel.hidden=true}
$('commandResults')?.addEventListener('click',event=>{const button=event.target.closest('[data-command-target]');if(button)navigateTo(button.dataset.commandTarget)});
$('commandInput')?.addEventListener('input',event=>renderCommandResults(event.target.value));
$('commandPalette')?.addEventListener('click',event=>{if(event.target===$('commandPalette'))closeCommandPalette()});
document.addEventListener('keydown',event=>{if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='k'){event.preventDefault();openCommandPalette()}else if(event.key==='Escape'){closeCommandPalette();closeSidebar()}});
async function api(url, options={}) { const r=await fetch(url,{headers:{'Content-Type':'application/json'},...options}); const data=await r.json(); if(!r.ok) throw new Error(data.detail||'Request failed'); return data; }
async function loadRoutingPreview(){
 const category=$('routingCategory')?.value||'Reasoning';
 $('routingPreview').textContent='Calculating local candidate order…';
 try{
  const d=await api(`/api/models/routing?category=${encodeURIComponent(category)}`);
  $('routingPreview').innerHTML=(d.candidates||[]).map(m=>`<div class="modelrow"><div><b>#${m.rank} ${esc(m.model_id)}</b><small>${esc(m.provider)} · ${m.free_eligible?'explicitly free':'paid access enabled'} · routing score ${m.routing_score} · reliability ${m.runtime_reliability===null?'not measured':Math.round(m.runtime_reliability*100)+'%'} · average latency ${m.avg_latency_ms||'—'} ms</small></div><span class="badge">${m.cooldown_active?'COOLDOWN':'READY'}</span></div>`).join('')||'<div class="empty">No eligible models for this category. Discover models and run a category screen first.</div>';
  $('routingPreview').insertAdjacentHTML('beforeend',`<p class="hint">${esc(d.policy)}</p>`);
 }catch(e){$('routingPreview').textContent=e.message;}
}
async function loadProviderUsage(){
 const summaryHost=$('usageSummary'),costHost=$('usageCosts'),providerHost=$('usageProviders'),eventsHost=$('usageEvents');
 if(!summaryHost||!costHost||!providerHost||!eventsHost)return;
 summaryHost.textContent='Loading measured provider usage…';
 const days=Number($('usageDays')?.value||30);
 const number=value=>value===null||value===undefined?'Unknown':Number(value).toLocaleString();
 const cost=value=>value===null||value===undefined?'Unknown':Number(value).toLocaleString(undefined,{maximumFractionDigits:8});
 try{
  const [s,e,p]=await Promise.all([api(`/api/usage/summary?days=${days}`),api('/api/usage/events?limit=100'),api('/api/usage/policies')]);
  providerUsagePolicies=p.policies||[];
  const t=s.totals||{};
  summaryHost.innerHTML=`<div class="stats"><article><small>REQUESTS</small><strong>${number(t.requests)}</strong><span>${number(t.succeeded)} succeeded · ${number(t.failed)} failed</span></article><article><small>TOTAL TOKENS</small><strong>${number(t.total_tokens)}</strong><span>${number(t.unknown_token_events)} requests with unknown totals</span></article><article><small>PROMPT TOKENS</small><strong>${number(t.prompt_tokens)}</strong><span>Provider-reported only</span></article><article><small>COMPLETION TOKENS</small><strong>${number(t.completion_tokens)}</strong><span>Provider-reported only</span></article></div><p class="hint">${number(t.blocked)} calls blocked by daily limits · ${number(t.in_progress)} currently in progress</p><p class="hint">${esc(s.note||'Missing usage is unknown; no costs are estimated.')}</p>`;
  costHost.innerHTML=(s.reported_costs||[]).map(x=>`<div class="modelrow"><div><b>${esc(cost(x.reported_cost))} ${esc(x.currency)}</b><small>${number(x.events)} events with a reported cost</small></div></div>`).join('')||'<div class="empty">No provider-reported costs in this period.</div>';
  providerHost.innerHTML=(s.providers||[]).map(x=>`<div class="modelrow"><div><b>${esc(x.provider_name)}</b><small>${number(x.requests)} calls · ${number(x.failed)} failed · ${number(x.blocked)} blocked · prompt ${number(x.prompt_tokens)} · completion ${number(x.completion_tokens)} · total ${number(x.total_tokens)} tokens</small></div></div>`).join('')||'<div class="empty">No provider requests recorded in this period.</div>';
  const policySelect=$('usagePolicyProvider'),priorSelection=policySelect.value;
  policySelect.innerHTML=providerUsagePolicies.map(x=>`<option value="${x.provider_id}">${esc(x.provider_name)}</option>`).join('')||'<option value="">Connect a provider first</option>';
  if(providerUsagePolicies.some(x=>String(x.provider_id)===priorSelection))policySelect.value=priorSelection;
  selectUsagePolicy();
  $('usagePolicyList').innerHTML=providerUsagePolicies.map(x=>`<div class="modelrow"><div><b>${esc(x.provider_name)}</b><small>Today: ${number(x.daily_requests_used)} / ${x.daily_request_limit===0?'Unlimited':number(x.daily_request_limit)} calls · ${x.remaining_today===null?'No cap':`${number(x.remaining_today)} remaining`}</small></div></div>`).join('')||'<div class="empty">Add a provider to configure a daily generation-call limit.</div>';
  eventsHost.innerHTML=(e.events||[]).map(x=>{const total=x.total_tokens===null||x.total_tokens===undefined?'Unknown':number(x.total_tokens)+(x.total_tokens_derived?' · derived':'');const reportedCost=x.reported_cost===null||x.reported_cost===undefined?'Cost unknown':`${cost(x.reported_cost)} ${x.cost_currency||'currency unspecified'}`;return `<div class="modelrow"><div><b>${esc(x.provider_name)} · ${esc(x.model_id)}</b><small>${esc(x.operation)} · ${esc(x.status)} · ${esc(x.created_at)} · ${esc(x.duration_ms)} ms</small><small>Prompt ${number(x.prompt_tokens)} · Completion ${number(x.completion_tokens)} · Total ${esc(total)} · ${esc(reportedCost)} · ${esc(x.usage_source)}</small>${x.error_type?`<small>Failure type: ${esc(x.error_type)}</small>`:''}</div></div>`}).join('')||'<div class="empty">No provider request events recorded yet.</div>';
 }catch(err){summaryHost.textContent=err.message;costHost.textContent='Usage data unavailable.';providerHost.textContent='Usage data unavailable.';eventsHost.textContent='Usage data unavailable.';}
}

function selectUsagePolicy(){
 const selected=providerUsagePolicies.find(x=>String(x.provider_id)===$('usagePolicyProvider')?.value);
 if($('usageDailyLimit'))$('usageDailyLimit').value=selected?.daily_request_limit??0;
}
async function saveUsagePolicy(){
 const providerId=Number($('usagePolicyProvider')?.value||0),limit=Number($('usageDailyLimit')?.value);
 if(!providerId){$('usagePolicyNotice').textContent='Connect a provider before setting a limit.';return;}
 if(!Number.isInteger(limit)||limit<0||limit>10000){$('usagePolicyNotice').textContent='Enter a whole number from 0 to 10,000.';return;}
 $('usagePolicyNotice').textContent='Saving daily generation-call limit…';
 try{const result=await api(`/api/usage/policies/${providerId}`,{method:'PUT',body:JSON.stringify({daily_request_limit:limit})});$('usagePolicyNotice').textContent=result.message;await loadProviderUsage();}
 catch(error){$('usagePolicyNotice').textContent=error.message;}
}

async function refresh(){try{const d=await api('/api/overview');$('providerCount').textContent=d.providers.length;$('modelCount').textContent=d.models.length;$('taskCount').textContent=d.tasks.length;
$('providerList').innerHTML=d.providers.map(p=>`<div class="providerrow"><div><b>${esc(p.name)}</b><small>${esc(p.base_url)}</small></div><div><button class="subtle" onclick="discover(${p.id})">Discover</button> <button class="subtle" onclick="evaluateModels(${p.id})">Test models</button> <button class="subtle" onclick="verifyToolCalling(${p.id})">Verify tools</button> <button class="danger" onclick="removeProvider(${p.id})">Remove</button></div></div>`).join('')||'<div class="empty">No providers connected.</div>';
const benchmarkSelect=$('benchmarkProvider');if(benchmarkSelect){const selected=benchmarkSelect.value;benchmarkSelect.innerHTML=d.providers.map(p=>`<option value="${p.id}">${esc(p.name)} · #${p.id}</option>`).join('')||'<option value="">Connect a provider first</option>';if(d.providers.some(p=>String(p.id)===selected))benchmarkSelect.value=selected;}
$('modelList').innerHTML=d.models.map(m=>`<div class="modelrow"><div><b>${esc(m.display_name)}</b><small>${esc(m.provider_name)} · ${m.categories.map(esc).join(', ')}</small></div><span class="badge">${m.free_eligible?'FREE-ELIGIBLE':(m.routing_enabled?'PAID ACCESS ENABLED':'BLOCKED BY FREE-ONLY POLICY')} · tool calls: ${esc(m.tool_calling_status||'unknown')} · ${esc(m.status)} · ${m.score}*</span></div>`).join('')||'<div class="empty">No models discovered yet. Add a provider and run discovery.</div>';
$('rankingList').innerHTML=(d.scores||[]).map(s=>`<div class="modelrow"><div><b>${esc(s.category)} · ${esc(s.model_id)}</b><small>${esc(s.provider_name)} · ${s.status} · ${s.score}/100 · ${s.evaluated_at}</small></div><span class="badge">${s.score}</span></div>`).join('')||'No capability screening results yet.';
$('taskList').innerHTML=d.tasks.map(t=>`<div class="taskrow"><div><b>${esc(t.prompt.slice(0,100))}</b><small>${esc(t.id)} · ${esc(t.category)} ${t.selected_model?'· '+esc(t.selected_model):''}</small>${t.result?`<small class="result">${esc(t.result.slice(0,300))}</small>`:''}${t.error?`<small>${esc(t.error)}</small>`:''}</div><span class="tag ${t.status==='completed'?'':'muted'}">${esc(t.status)}</span></div>`).join('')||'<div class="empty">Your task history will appear here.</div>';
}catch(e){$('taskNotice').textContent=e.message}}
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
let providerPresets=[];
async function loadProviderCatalog(){try{const d=await api('/api/providers/catalog');providerPresets=d.providers||[];const sel=$('providerPreset');if(sel){sel.innerHTML='<option value="">Custom OpenAI-compatible provider</option>'+providerPresets.map(p=>`<option value="${esc(p.id)}">${esc(p.name)}</option>`).join('');}const policy=$('providerPolicyNotice');if(policy)policy.textContent=d.policy;}catch(e){/* The form remains usable with a custom endpoint. */}}
$('providerPreset').addEventListener('change',()=>{const p=providerPresets.find(x=>x.id===$('providerPreset').value);if(!p)return;$('pname').value=p.name;$('purl').value=p.base_url||'';if(!p.base_url)$('purl').focus();});
loadProviderCatalog();
$('providerForm').addEventListener('submit',async e=>{e.preventDefault();try{await api('/api/providers',{method:'POST',body:JSON.stringify({name:$('pname').value,base_url:$('purl').value,api_key:$('pkey').value})});$('providerForm').reset();$('taskNotice').textContent='Provider saved. Click Discover beside it to import models.';refresh()}catch(err){$('taskNotice').textContent=err.message}});
async function discover(id){$('taskNotice').textContent='Discovering models…';try{const d=await api(`/api/providers/${id}/discover`,{method:'POST'});$('taskNotice').textContent=`Discovered ${d.discovered} models. Initial categories are metadata-based estimates, not benchmark-verified.`;refresh()}catch(e){$('taskNotice').textContent=e.message}}
async function discoverAllProviders(){if(!confirm('Refresh model catalogues from every enabled provider? This contacts each provider /models endpoint but does not run model tests or chat completions.'))return;$('taskNotice').textContent='Refreshing provider model catalogues…';try{const d=await api('/api/models/discover-all',{method:'POST'});const failed=(d.results||[]).filter(x=>x.status==='failed');$('taskNotice').textContent=`Catalogue refresh: ${d.providers_succeeded}/${d.providers_checked} providers succeeded · ${d.models_discovered} model records refreshed${failed.length?` · ${failed.length} provider(s) failed`:''}. No capability prompts were sent.`;await refresh();await loadCapabilityMap()}catch(e){$('taskNotice').textContent=e.message}}
async function removeProvider(id){if(!confirm('Remove this provider and its discovered models?'))return;try{await api(`/api/providers/${id}`,{method:'DELETE'});refresh()}catch(e){alert(e.message)}}
async function submitTask(){const prompt=$('prompt').value.trim();if(!prompt){$('taskNotice').textContent='Enter a task description first.';return}try{const t=await api('/api/tasks',{method:'POST',body:JSON.stringify({prompt,category:$('category').value||null})});$('taskNotice').textContent=`Task ${t.id} queued durably · detected category: ${t.category}.`; $('prompt').value='';refresh();poll(t.id)}catch(e){$('taskNotice').textContent=e.message}}
async function poll(id){for(let i=0;i<45;i++){await new Promise(r=>setTimeout(r,1800));try{const t=await api(`/api/tasks/${id}`);refresh();if(['completed','failed'].includes(t.status)){ $('taskNotice').textContent=t.status==='completed'?`Task ${id} completed using ${t.selected_model}.`:`Task ${id} failed: ${t.error}`;loadRoutingPreview();return}}catch(e){return}}}
refresh();setInterval(refresh,10000);loadRoutingPreview();loadProviderUsage();

async function evaluateModels(id){if(!confirm('Run live capability tests for explicitly free models only (unless paid-model access was deliberately enabled in deployment settings)? Up to 70 API requests may consume free-tier quota.'))return;$('taskNotice').textContent='Running capability screening. This may take a while…';try{const d=await api(`/api/providers/${id}/evaluate?max_models=10`,{method:'POST'});$('taskNotice').textContent=`Screening finished: ${d.tested_models} models, ${d.tests_run} tests. Scores are preliminary heuristics, not benchmark rankings.`;await refresh()}catch(e){$('taskNotice').textContent=e.message}}
async function verifyToolCalling(id){if(!confirm('Send one live, no-op tool-calling probe to up to 3 explicitly free models? This checks the model response protocol only; it does not execute any real NEXUS tools. Provider quota may be consumed.'))return;$('taskNotice').textContent='Checking native tool-calling support…';try{const d=await api(`/api/providers/${id}/verify-tool-calling?max_models=3`,{method:'POST'});$('taskNotice').textContent=`Tool-calling checks completed: ${(d.results||[]).map(x=>`${x.model_id}: ${x.status}`).join(' · ')}. ${d.note}`;await refresh()}catch(e){$('taskNotice').textContent=e.message}}
let activeBenchmarkRun=null;
async function runBenchmark(){
 const providerId=Number($('benchmarkProvider')?.value||0), maxModels=Number($('benchmarkMaxModels')?.value||3);
 if(!providerId){$('benchmarkNotice').textContent='Connect a provider and discover its models first.';return;}
 const calls=maxModels*7;
 if(!confirm(`Run the v1.9.1 benchmark suite? Up to ${maxModels} explicitly free models × 7 cases = ${calls} live provider requests. Free-tier quota may be consumed.`))return;
 $('benchmarkNotice').textContent='Queueing benchmark run…';
 try{const d=await api('/api/benchmarks/run',{method:'POST',body:JSON.stringify({provider_id:providerId,max_models:maxModels,categories:[]})});activeBenchmarkRun=d.run_id;$('benchmarkNotice').textContent=`Benchmark queued: ${d.model_count} models, ${d.case_count} cases, up to ${d.request_count} provider requests. Monitor progress in Operations.`;await loadBenchmarkRuns();}
 catch(e){$('benchmarkNotice').textContent=e.message;}
}
async function showBenchmarkRun(id){
 activeBenchmarkRun=id;$('benchmarkReport').textContent='Loading report…';
 try{const d=await api(`/api/benchmarks/runs/${encodeURIComponent(id)}`), run=d.run, summary=run.summary||{};
 let html=`<div class="notice">Run ${esc(run.id)} · ${esc(run.status)} · suite ${esc(run.suite_version)} · ${esc(run.created_at||'')}</div>`;
 if(summary.models?.length){html+=summary.models.map((m,i)=>`<div class="taskrow"><div><b>#${i+1} ${esc(m.model_id)}</b><small>Rubric score: ${m.rubric_score}/100 · Reliability: ${m.success_rate}% · Successful tests: ${m.successful_tests}/${m.total_tests} · Average latency: ${m.avg_latency_ms??'n/a'} ms</small></div></div>`).join('');}
 html+=(d.results||[]).map(r=>{const rubric=r.rubric||{};return `<div class="taskrow"><div><b>${esc(r.model_id)} · ${esc(r.category)} · ${esc(r.case_title)}</b><small>${r.score}/100 · ${r.passed_checks}/${r.total_checks} rubric checks · ${r.latency_ms} ms · ${esc(r.status)}</small><small>${(rubric.checks||[]).map(c=>`${c.passed?'✓':'○'} ${esc(c.label)}`).join(' · ')}</small>${r.error?`<small>${esc(r.error)}</small>`:''}${r.response_excerpt?`<details><summary>Response excerpt</summary><pre class="result" style="white-space:pre-wrap">${esc(r.response_excerpt)}</pre></details>`:''}</div></div>`}).join('');
 if(summary.ranking_note)html+=`<p class="hint">${esc(summary.ranking_note)}</p>`;
 $('benchmarkReport').innerHTML=html;
 }catch(e){$('benchmarkReport').textContent=e.message;}
}
async function loadBenchmarkRuns(){
 try{const d=await api('/api/benchmarks/runs?limit=12');$('benchmarkRuns').innerHTML=(d.runs||[]).map(r=>`<div class="taskrow"><div><b>${esc(r.provider_name)} · ${esc(r.status)}</b><small>${esc(r.id)} · ${esc(r.suite_version)} · ${esc(r.created_at||'')} · ${r.model_count} models · ${r.case_count} cases</small><button class="subtle" onclick="showBenchmarkRun('${esc(r.id)}')">Open report</button></div></div>`).join('')||'<div class="empty">No benchmark history yet.</div>';if(activeBenchmarkRun){const current=(d.runs||[]).find(r=>r.id===activeBenchmarkRun);if(current&&['completed','partial','failed'].includes(current.status))await showBenchmarkRun(activeBenchmarkRun);}}
 catch(e){$('benchmarkNotice').textContent=e.message;}
}



async function runCouncil(){
 const goal=$('councilGoal').value.trim();
 if(goal.length<10){$('councilNotice').textContent='Enter a goal of at least 10 characters.';return}
 if(!confirm('Run the Agent Council? It will make up to 4 live model requests and may consume provider quota.'))return;
 $('councilNotice').textContent='Council is consulting its agents and preparing a synthesis…';
 $('councilOutput').innerHTML='';
 try{
  const d=await api('/api/council/run',{method:'POST',body:JSON.stringify({goal,max_agents:Number($('councilSeats').value),project:activeProject()})});
  $('councilNotice').textContent=`Council ${d.id} completed · Project: ${d.project} · Memories used: ${(d.memories_used||[]).length} · Coordinator: ${d.coordinator_model||'unavailable'}.`;
  $('councilOutput').innerHTML=d.contributions.map(x=>`<div class="taskrow"><div><b>${esc(x.role)} · ${esc(x.model)}</b><small>${esc(x.contribution||x.error||'No contribution')}</small></div><span class="tag muted">${x.contribution?'contributed':'failed'}</span></div>`).join('')+`<div class="taskrow"><div><b>COORDINATOR DECISION</b><small class="result">${esc(d.decision)}</small></div></div>`;
 }catch(e){$('councilNotice').textContent=e.message}
}


async function runWorkflow(){
 const goal=$('workflowGoal').value.trim();
 if(goal.length<10){$('workflowNotice').textContent='Describe a goal using at least 10 characters.';return}
 if(!confirm('Run a multi-step workflow? Planning, worker and review calls may consume API quota.'))return;
 $('workflowNotice').textContent='Planning the goal and preparing bounded work steps…';
 $('workflowOutput').innerHTML='';
 try{
  const d=await api('/api/workflows/run',{method:'POST',body:JSON.stringify({goal,max_steps:Number($('workflowSteps').value),project:activeProject()})});
  $('workflowNotice').textContent=`Workflow ${d.id} · ${d.status} · Project: ${d.project} · Memories used: ${(d.memories_used||[]).length} · ${d.steps.length} steps.`;
  const plan=(d.plan||[]).map(s=>`<div class="taskrow"><div><b>Step ${s.index}: ${esc(s.title)}</b><small>${esc(s.objective)}</small></div></div>`).join('');
  const outputs=(d.steps||[]).map(s=>`<div class="taskrow"><div><b>${esc(s.step.title)} · ${esc(s.model)}</b><small>${esc(s.output||s.error||'No output')}</small></div><span class="tag muted">${esc(s.status)}</span></div>`).join('');
  let ledger='';
  try{
   const stepData=await api(`/api/workflows/${d.id}/steps`);
   ledger='<div class="eyebrow">PERSISTENT DELEGATION LEDGER</div>'+(stepData.steps||[]).map(x=>`<div class="taskrow"><div><b>${esc(x.title)} · ${esc(x.assigned_model||'unassigned')}</b><small>${esc(x.status)} · ${esc(x.started_at||'not started')} ${x.completed_at?'→ '+esc(x.completed_at):''}</small></div></div>`).join('');
  }catch(e){}
  $('workflowOutput').innerHTML=plan+outputs+ledger+`<div class="taskrow"><div><b>REVIEWED RESULT</b><small class="result">${esc(d.final_result||d.error||'No final result')}</small></div></div>`;
 }catch(e){$('workflowNotice').textContent=e.message}
}


async function runAgentToolChat(){
 const prompt=$('agentToolPrompt').value.trim();
 if(prompt.length<2){$('agentToolNotice').textContent='Describe the task first.';return}
 $('agentToolNotice').textContent='Running with a verified tool-calling model…';$('agentToolResult').textContent='';
 try{
  const d=await api('/api/agents/tool-chat',{method:'POST',body:JSON.stringify({prompt,max_tool_calls:Number($('agentToolMax').value)})});
  $('agentToolNotice').textContent=`${d.status} · Model: ${d.model} · Tool calls: ${(d.tool_calls||[]).length}. ${d.note||''}`;
  $('agentToolResult').textContent=d.answer||JSON.stringify(d.tool_calls,null,2);
  if((d.tool_calls||[]).some(x=>x.result?.status==='pending_approval'))await loadToolRequests();
 }catch(e){$('agentToolNotice').textContent=e.message}
}

function toggleToolContent(){ $('toolContentWrap').style.display=$('toolAction').value==='workspace_write'?'block':'none'; }
async function requestWorkspaceTool(){
 const path=$('toolPath').value.trim(),tool=$('toolAction').value;
 if(!path){$('toolNotice').textContent='Enter a relative workspace path.';return}
 const body={tool,path};
 if(tool==='workspace_write')body.content=$('toolContent').value;
 try{
  const d=await api('/api/tools/request',{method:'POST',body:JSON.stringify(body)});
  $('toolNotice').textContent=`Request ${d.id}: ${d.status}. ${d.message}`;
  await loadToolRequests();
 }catch(e){$('toolNotice').textContent=e.message}
}
async function loadToolRequests(){
 try{
  const d=await api('/api/tools/requests');
  $('toolRequests').innerHTML=(d.requests||[]).map(x=>`<div class="taskrow"><div><b>${esc(x.tool)} · ${esc(x.path)}</b><small>${esc(x.id)} · ${esc(x.status)} ${x.result?'· '+esc(x.result.slice(0,240)):''}</small></div>${x.status==='pending_approval'?`<span><button class="primary" onclick="approveTool('${esc(x.id)}')">Approve</button> <button class="danger" onclick="denyTool('${esc(x.id)}')">Deny</button></span>`:''}</div>`).join('')||'<div class="empty">No tool requests yet.</div>';
 }catch(e){$('toolNotice').textContent=e.message}
}
async function approveTool(id){if(!confirm('Approve creation of this new file inside the NEXUS workspace?'))return;try{const d=await api(`/api/tools/requests/${id}/approve`,{method:'POST'});$('toolNotice').textContent=d.message;loadToolRequests()}catch(e){$('toolNotice').textContent=e.message}}
async function denyTool(id){try{await api(`/api/tools/requests/${id}/deny`,{method:'POST'});$('toolNotice').textContent='Write request denied.';loadToolRequests()}catch(e){$('toolNotice').textContent=e.message}}
loadToolRequests();


let researchSearchResults=[];
async function loadResearchSearchConfig(){
 try{const d=await api('/api/research/search-config');$('researchSearchConfigStatus').textContent=d.configured?'SearXNG endpoint configured · no API key required':d.message;}
 catch(e){$('researchSearchConfigStatus').textContent=e.message;}
}
async function searchResearchWeb(){
 const query=$('researchSearchQuery').value.trim();
 if(query.length<3){$('researchSearchNotice').textContent='Enter at least 3 characters.';return;}
 const allowed_domains=$('researchAllowedDomains').value.split(',').map(x=>x.trim()).filter(Boolean);
 $('researchSearchNotice').textContent='Searching…';$('researchSearchResults').innerHTML='';
 try{
  const d=await api('/api/research/search',{method:'POST',body:JSON.stringify({query,count:8,allowed_domains})});
  researchSearchResults=d.results||[];
  $('researchSearchNotice').textContent=`Found ${d.count} results via ${d.provider}. ${d.note}`;
  $('researchSearchResults').innerHTML=researchSearchResults.map((x,i)=>`<div class="taskrow"><div><b>${esc(x.title)}</b><small>${esc(x.url)}</small><small>${esc(x.description)}</small><small>${esc(x.age||'')}</small></div><button class="subtle" onclick="fetchResearchSearchResult(${i})">Review & fetch</button></div>`).join('')||'<div class="empty">No eligible HTTPS results returned.</div>';
 }catch(e){$('researchSearchNotice').textContent=e.message;}
}
async function fetchResearchSearchResult(index){
 const item=researchSearchResults[index];if(!item)return;
 $('researchUrl').value=item.url;
 await fetchResearch();
}
loadResearchSearchConfig();

async function fetchResearch(){
 const url=$('researchUrl').value.trim();
 if(!url){$('researchNotice').textContent='Enter a public HTTPS URL.';return}
 $('researchNotice').textContent='Fetching and extracting page text…';
 try{
  const d=await api('/api/research/fetch',{method:'POST',body:JSON.stringify({url,project:activeProject(),published_at:$('researchPublishedAt').value.trim()||null})});
  $('researchNotice').textContent=`Saved source ${d.id}: ${d.title} (${d.characters} characters). Metadata signal score: ${d.source_assessment?.score ?? '—'}/100 (not a truth rating).`;
  $('researchText').textContent=d.text;
  await loadResearchSources();
 }catch(e){$('researchNotice').textContent=e.message}
}
async function loadResearchSources(){
 try{
  const d=await api(`/api/research/sources?project=${encodeURIComponent(activeProject())}`);
  $('researchSources').innerHTML=(d.sources||[]).map(x=>`<div class="taskrow"><div><b>${esc(x.title||x.url)}</b><small>${esc(x.id)} · ${esc(x.url)} · ${x.characters||0} chars · metadata signals ${x.source_assessment?.score ?? '—'}/100</small></div><button class="subtle" onclick="openResearchSource('${esc(x.id)}')">View</button></div>`).join('')||'<div class="empty">No research sources collected yet.</div>';
  $('researchSelection').innerHTML=(d.sources||[]).map(x=>`<label class="sourcepick"><input type="checkbox" class="researchSourceCheck" value="${esc(x.id)}"> ${esc(x.title||x.url)} <small>(${esc(x.id)})</small></label>`).join('')||'<div class="empty">Fetch sources above before analysis.</div>';
 }catch(e){$('researchNotice').textContent=e.message}
}
async function openResearchSource(id){
 try{const d=await api(`/api/research/sources/${id}?project=${encodeURIComponent(activeProject())}`);$('researchText').textContent=d.extracted_text||'';$('researchNotice').textContent=`Viewing ${d.title||d.url} · ${d.status}`}
 catch(e){$('researchNotice').textContent=e.message}
}
loadResearchSources();


async function analyzeResearch(){
 const goal=$('researchGoal').value.trim();
 const source_ids=[...document.querySelectorAll('.researchSourceCheck:checked')].map(x=>x.value);
 if(goal.length<10){$('researchAgentNotice').textContent='Enter a research question of at least 10 characters.';return}
 if(!source_ids.length||source_ids.length>5){$('researchAgentNotice').textContent='Select between one and five saved sources.';return}
 $('researchAgentNotice').textContent='Research agents are comparing sources and validating short evidence excerpts. Up to five provider calls may be used…';
 try{
  const d=await api('/api/research/analyze',{method:'POST',body:JSON.stringify({goal,source_ids,project:activeProject()})});
  activeResearchRunId=d.id;
  $('researchAgentNotice').textContent=`Research run ${d.id} completed · Project: ${d.project} · Memories used: ${(d.memories_used||[]).length} · ${d.findings.filter(x=>x.status==='completed').length} specialist agents succeeded.`;
  $('researchReport').textContent=d.report;
  renderResearchEvidence(d);
  await loadResearchRuns();
 }catch(e){$('researchAgentNotice').textContent=e.message}
}
function renderResearchEvidence(data){
 const claims=data.claims||[], relations=data.relations||[];
 $('researchSourceScores').innerHTML=(data.source_assessments||[]).map((x,i)=>`<div class="taskrow"><div><b>[S${i+1}] Source profile · metadata ${x.score}/100 · query relevance ${x.relevance?.score ?? '—'}/100</b><small>${esc(x.signals.join(' · '))}</small><small>Matched query terms: ${esc((x.relevance?.matched_terms||[]).join(', ')||'none')} · ${esc(x.warning||'')}</small></div></div>`).join('')||'';
 const sourceById=new Map((data.source_ids||[]).map((id,i)=>[id,`S${i+1}`]));
 $('researchEvidence').innerHTML=claims.map(c=>`<div class="taskrow"><div><b>${esc(c.claim_text)}</b><small>Claim ${esc(c.id)} · [${esc(sourceById.get(c.source_id)||c.source_id)}] · ${esc(c.claim_type||'finding')} · extraction confidence ${Math.round((c.confidence||0)*100)}% · excerpt match ${c.evidence_validated?'validated':'not validated'} · review: ${esc(c.review_status||'needs_review')}</small><small class="result">“${esc(c.evidence_excerpt)}”</small><span><button class="subtle" onclick="reviewResearchClaim('${esc(c.id)}','confirmed')">Confirm</button> <button class="subtle" onclick="reviewResearchClaim('${esc(c.id)}','disputed')">Dispute</button> <button class="subtle" onclick="reviewResearchClaim('${esc(c.id)}','unverified')">Unverified</button></span></div></div>`).join('')||'<div class="empty">No structured claims passed exact-excerpt validation. The narrative report may still be available; treat its claims as unverified.</div>';
 $('researchRelations').innerHTML=relations.map(r=>{const a=claims.find(c=>c.id===r.claim_a),b=claims.find(c=>c.id===r.claim_b);return `<div class="taskrow"><div><b>${esc(r.relation==='potential_conflict'?'Potential conflict':r.relation==='support'?'Possible support':'Related context')}</b><small>${esc(a?.claim_text||r.claim_a)} ↔ ${esc(b?.claim_text||r.claim_b)}</small><small>${esc(r.rationale||'No rationale supplied')} ${r.requires_human_review?'· Human review required':''}</small></div></div>`}).join('')||'';
}
async function reviewResearchClaim(id,verdict){
 try{const d=await api(`/api/research/claims/${id}/review`,{method:'POST',body:JSON.stringify({verdict})});$('researchAgentNotice').textContent=`Claim ${id} marked ${d.review_status}.`;if(activeResearchRunId)await openResearchRun(activeResearchRunId)}
 catch(e){$('researchAgentNotice').textContent=e.message}
}

async function loadResearchRuns(){
 try{
  const d=await api(`/api/research/runs?project=${encodeURIComponent(activeProject())}`);
  $('researchRuns').innerHTML=(d.runs||[]).map(x=>`<div class="taskrow"><div><b>${esc(x.goal.slice(0,130))}</b><small>${esc(x.id)} · ${esc(x.status)} · ${esc(x.created_at)}</small></div><button class="subtle" onclick="openResearchRun('${esc(x.id)}')">Open</button></div>`).join('')||'<div class="empty">No research reports yet.</div>';
 }catch(e){$('researchAgentNotice').textContent=e.message}
}
async function openResearchRun(id){
 try{
  const d=await api(`/api/research/runs/${id}?project=${encodeURIComponent(activeProject())}`);
  activeResearchRunId=id;
  $('researchReport').textContent=d.final_report||d.error||'No report available.';
  renderResearchEvidence(d);
  $('researchAgentNotice').textContent=`Viewing research run ${d.id} · ${d.status}`;
 }catch(e){$('researchAgentNotice').textContent=e.message}
}
loadResearchRuns();


let activeResearchRunId=null;
function activeProject(){
 const field=$('memoryProject');
 let slug=(field?.value||'default').trim().toLowerCase()
   .replace(/[^a-z0-9_-]+/g,'-').replace(/^[^a-z0-9]+/,'').slice(0,40);
 if(!slug)slug='default';
 return slug;
}
let memoryRefreshHandle=null;
function refreshMemoryListSoon(){
 if(memoryRefreshHandle)clearTimeout(memoryRefreshHandle);
 memoryRefreshHandle=setTimeout(()=>{loadMemories();loadResearchSources();loadResearchRuns()},350);
}
async function loadMemories(){
 const project=activeProject(),q=$('memorySearch').value.trim();
 try{
  const d=await api(`/api/memory?project=${encodeURIComponent(project)}&q=${encodeURIComponent(q)}`);
  $('memoryNotice').textContent=`Project "${d.project}" · ${d.count} memory entr${d.count===1?'y':'ies'}.`;
  $('memoryList').innerHTML=(d.memories||[]).map(m=>`<div class="taskrow"><div><b>${esc(m.title)}</b><small>${esc(m.id)} · ${esc(m.kind)} · ${esc((m.tags||[]).join(', '))} · ${esc(m.updated_at)}</small><small class="result">${esc(m.content.slice(0,600))}</small><small>Review: mark memory quality to improve future retrieval</small><span><button class="subtle" onclick="reviewMemory('${esc(m.id)}','useful')">Useful</button> <button class="subtle" onclick="reviewMemory('${esc(m.id)}','outdated')">Outdated</button> <button class="subtle" onclick="reviewMemory('${esc(m.id)}','incorrect')">Incorrect</button> <button class="danger" onclick="deleteMemory('${esc(m.id)}')">Delete</button></span></div></div>`).join('')||'<div class="empty">No memories in this project yet.</div>';
 }catch(e){$('memoryNotice').textContent=e.message}
}
async function saveMemory(){
 const title=$('memoryTitle').value.trim(),content=$('memoryContent').value.trim();
 if(title.length<2||content.length<2){$('memoryNotice').textContent='Add a title and memory content.';return}
 const tags=$('memoryTags').value.split(',').map(x=>x.trim()).filter(Boolean).slice(0,10);
 try{
  const d=await api('/api/memory',{method:'POST',body:JSON.stringify({project:activeProject(),kind:$('memoryKind').value,title,content,tags})});
  $('memoryNotice').textContent=`Saved memory ${d.id} in project "${d.project}".`;
  $('memoryTitle').value='';$('memoryContent').value='';$('memoryTags').value='';
  await loadMemories();
 }catch(e){$('memoryNotice').textContent=e.message}
}
async function deleteMemory(id){
 if(!confirm(`Delete memory ${id} from project "${activeProject()}"? This cannot be undone.`))return;
 try{
  await api(`/api/memory/${id}?project=${encodeURIComponent(activeProject())}`,{method:'DELETE'});
  $('memoryNotice').textContent=`Deleted memory ${id}.`;
  await loadMemories();
 }catch(e){$('memoryNotice').textContent=e.message}
}
async function saveResearchReport(){
 const report=$('researchReport').textContent.trim();
 const goal=$('researchGoal').value.trim();
 if(!report){$('researchAgentNotice').textContent='There is no report to save yet.';return}
 try{
  const title=('Research: '+(goal||'Saved report')).slice(0,160);
  const d=await api('/api/memory',{method:'POST',body:JSON.stringify({
   project:activeProject(),kind:'research',title,content:report.slice(0,8000),tags:['research','agent-report'],source_ref:activeResearchRunId
  })});
  $('researchAgentNotice').textContent=`Saved research report as memory ${d.id}${report.length>8000?' (first 8,000 characters only)':''}.`;
  await loadMemories();
 }catch(e){$('researchAgentNotice').textContent=e.message}
}
loadMemories();


async function reviewMemory(id,verdict){
 try{
  await api(`/api/memory/${id}/review`,{method:'POST',body:JSON.stringify({project:activeProject(),verdict})});
  $('memoryNotice').textContent=`Recorded ${verdict} feedback for memory ${id}. Future retrieval ranking will take this feedback into account.`;
 }catch(e){$('memoryNotice').textContent=e.message}
}


let activeOrchestratorRun=null, orchestratorPoll=null;
async function startOrchestrator(){
 const goal=$('orchestratorGoal').value.trim();if(goal.length<10){$('orchestratorNotice').textContent='Describe a goal of at least 10 characters.';return}
 $('orchestratorNotice').textContent='Creating bounded task plan…';$('orchestratorPlan').innerHTML='';$('orchestratorTasks').innerHTML='';$('orchestratorResult').textContent='';
 try{const d=await api('/api/orchestrator/run',{method:'POST',body:JSON.stringify({goal,project:activeProject(),max_tasks:Number($('orchestratorMax').value),max_concurrency:Number($('orchestratorConcurrency').value)})});activeOrchestratorRun=d.id;$('orchestratorPlan').innerHTML='<b>Execution plan</b>'+d.plan.map(t=>`<div class="taskrow"><div><b>${esc(t.title)}</b><small>${esc(t.id)} · ${esc(t.category)} · Depends on: ${esc(t.depends_on.join(', ')||'none')}</small><small>${esc(t.objective)}</small></div></div>`).join('')+'<div class="subpanel"><b>Acceptance criteria</b><ul>'+((d.acceptance_criteria||[]).map(x=>`<li>${esc(x)}</li>`).join('')||'<li>Criteria unavailable</li>')+'</ul></div>'+(d.team?`<div class="subpanel"><b>Automatically formed specialist team</b><small>Coordinator: ${esc(d.team.coordinator?.model_id||'Unavailable')}</small>${(d.team.task_assignments||[]).map(a=>`<div class="taskrow"><div><b>${esc(a.category)} · ${esc(a.task_title)}</b><small>Lead: ${esc(a.lead?.model_id||'No eligible model')} · Standby: ${esc((a.standby||[]).map(x=>x.model_id).join(', ')||'None')}</small></div></div>`).join('')}<small>${d.team.unique_specialist_models||0} unique specialist models · ${d.team.unassigned_tasks?.length||0} unassigned tasks</small></div>`:'');if(orchestratorPoll)clearInterval(orchestratorPoll);await pollOrchestrator();orchestratorPoll=setInterval(pollOrchestrator,1800)}catch(e){$('orchestratorNotice').textContent=e.message}
}
function renderTaskProposals(proposals,status){const host=$('orchestratorProposals');if(!host)return;const settled=['completed','partial','needs_review','failed'].includes(status);host.innerHTML=(proposals||[]).map(p=>`<div class="taskrow"><div><b>${esc(p.title)}</b><small>${esc(p.category)} · ${esc(p.status)} · Proposed by ${esc(p.proposed_by||'independent reviewer')}</small><small>Source: ${esc(p.source_task)} · Prerequisites: ${esc((p.depends_on||[]).join(', ')||'none')}</small><small>${esc(p.objective)}</small>${p.rationale?`<small>Reason: ${esc(p.rationale)}</small>`:''}${p.status==='pending'?`<div class="task-feedback"><button class="primary" ${settled?'':'disabled'} onclick="reviewDynamicTask('${activeOrchestratorRun}','${esc(p.id)}','approve')">Approve & continue</button><button class="subtle" onclick="reviewDynamicTask('${activeOrchestratorRun}','${esc(p.id)}','reject')">Reject</button>${settled?'':'<small>Available after the current run settles.</small>'}</div>`:''}</div></div>`).join('')||'<div class="empty">No follow-up task proposals. The reviewer may have found no material gaps.</div>'}
async function reviewDynamicTask(runId,proposalId,decision){try{const result=await api(`/api/orchestrator/${encodeURIComponent(runId)}/proposals/${encodeURIComponent(proposalId)}/${decision}`,{method:'POST'});if(decision==='approve'){$('orchestratorNotice').textContent=`Task ${result.task_key} approved and queued. Completed task checkpoints are preserved.`;activeOrchestratorRun=runId;if(orchestratorPoll)clearInterval(orchestratorPoll);await pollOrchestrator();orchestratorPoll=setInterval(pollOrchestrator,1800)}else{$('orchestratorNotice').textContent='Task proposal rejected and recorded.';await pollOrchestrator()}}catch(e){$('orchestratorNotice').textContent=e.message}}
async function pollOrchestrator(){if(!activeOrchestratorRun)return;try{const d=await api(`/api/orchestrator/${activeOrchestratorRun}`),r=d.run,tasks=d.tasks||[];await refreshTeamActivity();renderTaskProposals(d.task_proposals||[],r.status);$('orchestratorNotice').textContent=`Run ${r.id} · ${r.status.toUpperCase()} · ${tasks.filter(t=>t.status==='completed').length}/${tasks.length} completed`;$('orchestratorTasks').innerHTML=tasks.map(t=>`<div class="taskrow"><div><b>${esc(t.title)}</b><small>${esc(t.task_key)} · ${esc(t.category)} · ${esc(t.status)} · ${esc(t.assigned_model||'model pending')}</small><small>Attempts: ${t.attempts} · Duration: ${t.duration_ms==null?'—':t.duration_ms+' ms'} · Dependencies: ${esc(t.dependencies.join(', ')||'none')}</small>${(t.reviews||[]).map(rv=>`<small>${String(rv.feedback||'').startsWith('[same-specialty peer review]')?'Specialist peer review':'Independent reasoning review'}: ${rv.quality_score}/5 · ${esc(rv.verdict)} · Reviewer: ${esc(rv.reviewer_model||'—')}</small><small>${esc(String(rv.feedback||'').replace('[same-specialty peer review] ','').slice(0,700))}</small>`).join('')}${t.error?`<small>${esc(t.error)}</small>`:''}${t.status==='completed'&&t.assigned_model?`<div class="task-feedback"><small>Your rating for ${esc(t.assigned_model)} · 1 = poor, 5 = excellent</small><select id="agent-rating-${esc(t.task_key)}"><option value="5" ${t.feedback?.rating===5?'selected':''}>5 / 5</option><option value="4" ${t.feedback?.rating===4?'selected':''}>4 / 5</option><option value="3" ${t.feedback?.rating===3?'selected':''}>3 / 5</option><option value="2" ${t.feedback?.rating===2?'selected':''}>2 / 5</option><option value="1" ${t.feedback?.rating===1?'selected':''}>1 / 5</option></select><button class="subtle" onclick="submitAgentFeedback('${activeOrchestratorRun}','${esc(t.task_key)}')">Save feedback</button>${t.feedback?`<small>Saved rating: ${t.feedback.rating}/5 · ${esc(t.feedback.note||'')}</small>`:''}</div>`:''}</div></div>`).join('');if(d.agent_performance){$('agentPerformance').innerHTML=d.agent_performance.slice(0,10).map(a=>{const total=(a.completed_count||0)+(a.failed_count||0);const rate=total?Math.round((a.completed_count/total)*100):0;return `<div class="taskrow"><div><b>${esc(a.model_id)} · ${esc(a.category)}</b><small>${esc(a.provider_id===0?'Legacy aggregate':'Provider '+a.provider_id)} · Reviewed avg: ${a.quality_count?(a.quality_total/a.quality_count).toFixed(2)+'/5':'not rated'} · Success: ${rate}% · Samples: ${total}</small><small>Average duration: ${a.avg_duration_ms} ms · Updated: ${esc(a.updated_at||'—')}</small></div></div>`}).join('')||'No performance history yet.'}if(r.final_result)$('orchestratorResult').textContent=r.final_result;if(['completed','partial','needs_review','failed','cancelled'].includes(r.status)){clearInterval(orchestratorPoll);orchestratorPoll=null;loadSpecialistRegistry()}}catch(e){$('orchestratorNotice').textContent=e.message;if(orchestratorPoll)clearInterval(orchestratorPoll);orchestratorPoll=null}}


async function addTeamContext(){if(!activeOrchestratorRun){$('teamActivity').textContent='Start an orchestration run before sharing context.';return}const title=$('teamContextTitle').value.trim(),content=$('teamContextContent').value.trim();if(title.length<2||content.length<2){$('teamActivity').textContent='Enter a context title and at least two characters of context.';return}try{await api(`/api/orchestrator/${activeOrchestratorRun}/context`,{method:'POST',body:JSON.stringify({project:activeProject(),title,content,scope:'team'})});$('teamContextTitle').value='';$('teamContextContent').value='';await refreshTeamActivity();$('teamActivity').insertAdjacentHTML('afterbegin','<div class="notice">Context shared with the active team.</div>')}catch(e){$('teamActivity').textContent=e.message}}
async function refreshTeamActivity(){if(!activeOrchestratorRun)return;try{const d=await api(`/api/orchestrator/${activeOrchestratorRun}/team-activity`);const handoffs=d.handoffs||[];$('teamActivity').innerHTML=handoffs.slice(0,20).map(h=>`<div class="taskrow"><div><b>${esc(h.handoff_type.replaceAll('_',' '))} · ${esc(h.summary)}</b><small>${esc(h.from_task||'team')} ${h.to_task?'→ '+esc(h.to_task):''} · ${esc(h.from_agent||h.to_agent||'system')} · ${esc(h.created_at||'')}</small></div></div>`).join('')||'<div class="empty">No handoffs recorded yet.</div>'}catch(e){$('teamActivity').textContent=e.message}}
async function submitAgentFeedback(runId,taskKey){
 const rating=Number($(`agent-rating-${taskKey}`)?.value||5);
 try{const result=await api(`/api/orchestrator/${encodeURIComponent(runId)}/tasks/${encodeURIComponent(taskKey)}/feedback`,{method:'POST',body:JSON.stringify({rating})});$('orchestratorNotice').textContent=`Feedback saved · ${result.average_user_rating}/5 average across ${result.feedback_count} rating(s). Future specialist routing will consider this signal.`;await pollOrchestrator();loadSpecialistRegistry()}catch(e){$('orchestratorNotice').textContent=e.message}
}

async function runCouncilDeliberation(){
 const goal=$('councilGoal')?.value?.trim() || $('orchestratorGoal')?.value?.trim();
 if(!goal || goal.length<10){$('deliberationNotice').textContent='Enter a goal in the council goal field first.';return}
 $('deliberationNotice').textContent='Running independent positions, peer challenges and consensus…';
 $('deliberationOutput').innerHTML='';
 try{
  const d=await api('/api/council/deliberate',{method:'POST',body:JSON.stringify({goal,project:activeProject(),max_agents:3})});
  window.activeCouncilDeliberationId=d.id; $('resolveConflictsButton').hidden=false; $('conflictResolutionOutput').innerHTML='';
  $('deliberationNotice').textContent=`Deliberation ${d.id} · ${d.agents_used} agents · ${d.challenges_completed} peer challenges · ${d.rebuttals_completed||0} rebuttals · ${d.provider_calls} provider calls`;
  $('deliberationOutput').innerHTML=d.transcript.map(x=>`<div class="taskrow"><div><b>${esc(x.round||'Council')} · ${esc(x.role||x.reviewer||'Coordinator')} ${x.target_role?'→ '+esc(x.target_role):''}</b><small>${esc(x.model||x.reviewer_model||'')}</small><small>${esc(x.content||x.error||'No response')}</small></div></div>`).join('')+`<div class="subpanel"><b>Consensus and disagreements</b><pre style="white-space:pre-wrap;max-height:420px;overflow:auto">${esc(d.consensus)}</pre></div>`;
 }catch(e){$('deliberationNotice').textContent=e.message}
}


async function resolveCouncilConflicts(){
 const id=window.activeCouncilDeliberationId; if(!id){$('deliberationNotice').textContent='Run a council deliberation first.';return}
 const button=$('resolveConflictsButton');button.disabled=true;button.textContent='Resolving recorded disagreements…';
 $('conflictResolutionOutput').innerHTML='';
 try{
  const d=await api(`/api/council/deliberation/${encodeURIComponent(id)}/resolve`,{method:'POST'});
  const r=d.resolution||{};
  $('conflictResolutionOutput').innerHTML=`<div class="subpanel"><b>Conflict-resolution summary · ${esc(d.coordinator_model||'Coordinator')}</b><p>${esc(r.summary||'No summary')}</p>${(r.items||[]).map(x=>`<div class="taskrow"><div><b>${esc(x.issue)} · ${esc(x.status)}</b><small>${esc(x.resolution)}</small><small>Basis: ${esc(x.basis)}</small>${(x.evidence_needed||[]).length?`<small>Evidence needed: ${esc(x.evidence_needed.join('; '))}</small>`:''}</div></div>`).join('')}${(r.minority_positions||[]).length?`<b>Preserved minority positions</b><ul>${r.minority_positions.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:''}${(r.limitations||[]).length?`<b>Limitations</b><ul>${r.limitations.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:''}<small>This is a model-generated decision aid, not verified evidence.</small></div>`;
  $('deliberationNotice').textContent=`Conflict resolution ${d.status}${d.reused?' · existing result reused':''}.`;
 }catch(e){$('deliberationNotice').textContent=e.message}
 finally{button.disabled=false;button.textContent='Resolve recorded disagreements →'}
}

// Account gate: all workspace API calls are same-origin and use the HttpOnly session cookie.
(() => {
  let authMode = "login";
  const gate = document.getElementById("auth-gate");
  if (!gate) return;
  const form = document.getElementById("auth-form");
  const error = document.getElementById("auth-error");
  const help = document.getElementById("auth-help");
  const submit = document.getElementById("auth-submit");
  const loginTab = document.getElementById("auth-login-tab");
  const registerTab = document.getElementById("auth-register-tab");
  const setMode = mode => {
    authMode = mode;
    loginTab.classList.toggle("active", mode === "login");
    registerTab.classList.toggle("active", mode === "register");
    submit.textContent = mode === "login" ? "Sign in" : "Create account";
    help.textContent = mode === "login" ? "Use your account password." : "Use at least 12 characters.";
    document.getElementById("auth-password").autocomplete = mode === "login" ? "current-password" : "new-password";
    error.textContent = "";
  };
  loginTab?.addEventListener("click", () => setMode("login"));
  registerTab?.addEventListener("click", () => setMode("register"));
  form?.addEventListener("submit", async event => {
    event.preventDefault(); error.textContent = "";
    const payload = {email: document.getElementById("auth-email").value, password: document.getElementById("auth-password").value};
    try {
      const response = await fetch(`/api/auth/${authMode === "login" ? "login" : "register"}`, {
        method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify(payload), credentials: "same-origin"
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Authentication failed.");
      if (authMode === "register") { setMode("login"); error.textContent = "Account created. Sign in now."; return; }
      location.reload();
    } catch (err) { error.textContent = err.message || "Unable to sign in."; }
  });
  document.getElementById("logout-button")?.addEventListener("click", async () => {
    await fetch("/api/auth/logout", {method:"POST", credentials:"same-origin"}); location.reload();
  });
  fetch("/api/auth/me", {credentials:"same-origin"}).then(r=>r.json()).then(data=>{
    if (!data.authenticated) { gate.style.display = "grid"; document.querySelectorAll("body > :not(#auth-gate)").forEach(el=>el.style.filter="blur(5px)"); }
    else { const email=document.getElementById("account-email"); if(email) email.textContent=data.account.email; }
  }).catch(()=>{gate.style.display="grid";});
})();


let selectedJobId=null;
async function loadJobEvents(id){
 selectedJobId=id;
 try{const d=await api(`/api/jobs/${encodeURIComponent(id)}/events`);$('jobEventLog').innerHTML=(d.events||[]).map(e=>`<div class="taskrow"><div><b>${esc(e.event)} · ${esc(e.level)}</b><small>${esc(e.created_at||'')} · ${esc(e.detail||'')}</small></div></div>`).join('')||'<div class="empty">No events recorded for this job yet.</div>';}catch(e){$('jobEventLog').textContent=e.message}
}
async function cancelDurableJob(id){if(!confirm('Request cancellation for this job? An active provider request may finish first.'))return;try{await api(`/api/jobs/${encodeURIComponent(id)}/cancel`,{method:'POST'});await loadOperations();await loadJobEvents(id)}catch(e){$('operationsSummary').textContent=e.message}}
async function retryDurableJob(id){if(!confirm('Requeue this failed or cancelled job? Provider calls may consume quota again.'))return;try{await api(`/api/jobs/${encodeURIComponent(id)}/retry`,{method:'POST',body:JSON.stringify({max_attempts:3})});await loadOperations();await loadJobEvents(id)}catch(e){$('operationsSummary').textContent=e.message}}
async function loadOperations(){
 try{
  const [summary,jobs]=await Promise.all([api('/api/operations/summary'),api('/api/jobs?limit=30')]);
  const counts=summary.counts||{};
  $('operationsSummary').textContent=`${summary.total} total jobs · ${counts.queued||0} queued · ${counts.running||0} running · ${counts.completed||0} completed · ${counts.failed||0} failed · ${counts.cancelled||0} cancelled · ${summary.event_count||0} events`;
  $('operationsJobs').innerHTML=(jobs.jobs||[]).map(j=>`<div class="taskrow"><div><b>${esc(j.job_type)} · ${esc(j.status)}</b><small>${esc(j.id)} · ${esc(j.created_at||'')} · Attempts ${j.attempts}/${j.max_attempts}</small><small>${Math.round((j.progress||0)*100)}% · ${esc(j.progress_note||'No progress detail')} ${j.error?'· '+esc(j.error):''}</small><div class="progress" style="height:6px;background:#252b3a;border-radius:8px;overflow:hidden;margin-top:6px"><div style="height:6px;width:${Math.max(0,Math.min(100,(j.progress||0)*100))}%;background:#72a7ff"></div></div><span><button class="subtle" onclick="loadJobEvents('${esc(j.id)}')">Events</button> ${['queued','running'].includes(j.status)?`<button class="danger" onclick="cancelDurableJob('${esc(j.id)}')">Cancel</button>`:''} ${['failed','cancelled'].includes(j.status)?`<button class="subtle" onclick="retryDurableJob('${esc(j.id)}')">Retry</button>`:''}</span></div></div>`).join('')||'<div class="empty">No durable jobs yet. Start an orchestrator run to see it here.</div>';
  if(selectedJobId && (jobs.jobs||[]).some(j=>j.id===selectedJobId)) await loadJobEvents(selectedJobId);
 }catch(e){$('operationsSummary').textContent=e.message}
}
async function loadSystemReadiness(){
 const status=$('readinessStatus'),box=$('readinessChecks');if(!status||!box)return;
 try{const d=await api('/api/system/readiness');status.textContent=`${d.status.toUpperCase()} · ${d.summary.blockers} blocker(s) · ${d.summary.warnings} warning(s) · ${d.summary.enabled_providers} enabled provider(s) · no live provider calls made`;
 box.innerHTML=(d.checks||[]).map(c=>`<div class="taskrow"><div><b>${esc(c.id.replaceAll('_',' ').toUpperCase())} · ${esc(c.status.toUpperCase())}</b><small>${esc(c.detail)}</small></div></div>`).join('');
 }catch(e){status.textContent=e.message;box.innerHTML=''}
}
loadSystemReadiness();setInterval(()=>{if(document.visibilityState==='visible')loadSystemReadiness()},30000);

loadOperations();setInterval(()=>{if(document.visibilityState==='visible')loadOperations()},3000);


async function loadSpecialistRegistry(){
 const box=$('specialistRegistry');if(!box)return;
 try{const d=await api('/api/agents/specialists');box.innerHTML=(d.categories||[]).map(c=>`<div class="taskrow"><div><b>${esc(c.category)} · ${c.available?c.specialists.length+' eligible':'unavailable'}</b><small>${(c.specialists||[]).slice(0,3).map(m=>{const l=m.learning||{};const human=l.average_user_rating==null?'':` · user ${Number(l.average_user_rating).toFixed(1)}/5 (${l.user_rating_count||0})`;const history=l.sample_count?` · ${Math.round((l.success_rate||0)*100)}% success · ${Math.round((l.confidence||0)*100)}% confidence${human}`:' · no outcome history';return `${esc(m.model_id)} (${Number(m.score).toFixed(1)}${history})`}).join(' · ')||'Connect an eligible model for this category.'}</small></div></div>`).join('')+'<small>Adaptive scores combine specialist capability, benchmark screening and confidence-adjusted task outcomes. They are routing heuristics, not guarantees of quality. Free-first eligibility policy applies.</small>';}catch(e){box.textContent=e.message}
}

loadSpecialistRegistry();loadBenchmarkRuns();setInterval(()=>{if(document.visibilityState==='visible')loadBenchmarkRuns()},7000);

// Project workspace dashboard: inspection is read-only; snapshots and test runs are explicit actions.
function workspacePath(){return ($('workspaceProjectPath')?.value||'.').trim()||'.'}
async function refreshWorkspaceDashboard(){
 const notice=$('workspaceDashboardNotice'); if(notice)notice.textContent='Loading project snapshots and test history…';
 try{
  const path=encodeURIComponent(workspacePath());
  const [snapshots,tests]=await Promise.all([api(`/api/build/snapshots?path=${path}`),api('/api/build/tests/runs')]);
  $('workspaceSnapshots').innerHTML=(snapshots.snapshots||[]).map(x=>`<div class="taskrow"><div><b>${esc(x.created_at||'Snapshot')} · ${x.file_count} files</b><small>${esc(x.id)} · ${Number(x.total_bytes||0).toLocaleString()} bytes</small></div><button class="subtle" onclick="previewWorkspaceRestore('${esc(x.id)}')">Preview restore</button></div>`).join('')||'<div class="empty">No snapshots for this path.</div>';
  $('workspaceTestRuns').innerHTML=(tests.runs||[]).map(x=>`<div class="taskrow"><div><b>${esc(x.id)} · ${esc(x.status)}</b><small>${esc(x.project_path)} · ${esc(x.created_at||'')}</small>${x.result?`<small>${esc(x.result.summary||x.result.error||x.result.status||'Result available')}</small>`:''}</div>${x.status==='pending_approval'?`<span><button class="subtle" onclick="approveWorkspaceTestRun('${esc(x.id)}')">Approve</button> <button class="danger" onclick="denyWorkspaceTestRun('${esc(x.id)}')">Deny</button></span>`:''}</div>`).join('')||'<div class="empty">No test runs yet.</div>';
  if(notice)notice.textContent='Dashboard refreshed. Test runs remain pending until explicitly approved.';
 }catch(e){if(notice)notice.textContent=e.message}
}
async function inspectWorkspaceProject(){
 const box=$('workspaceInspection');box.textContent='Inspecting files without executing project code…';
 try{const d=await api('/api/build/inspect',{method:'POST',body:JSON.stringify({path:workspacePath()})});box.innerHTML=`<div class="taskrow"><div><b>${esc(d.status)} · ${d.files_inspected} files · ${d.errors} errors</b><small>Execution performed: no</small></div></div>`+(d.findings||[]).map(f=>`<div class="taskrow"><div><b>${esc(f.severity)} · ${esc(f.file)} · ${esc(f.check)}</b><small>${esc(f.message)}</small></div></div>`).join('')||'<div class="empty">No static inspection findings.</div>'; $('workspaceDashboardNotice').textContent='Static inspection complete. Runtime behavior and dependencies were not tested.'}
 catch(e){box.textContent=e.message}
}
async function createWorkspaceSnapshot(){
 try{const d=await api('/api/build/snapshots',{method:'POST',body:JSON.stringify({path:workspacePath()})});$('workspaceDashboardNotice').textContent=`Snapshot ${d.id} created: ${d.files} files, ${d.total_bytes} bytes. Secrets and excluded folders were omitted.`;await refreshWorkspaceDashboard()}
 catch(e){$('workspaceDashboardNotice').textContent=e.message}
}
async function previewWorkspaceRestore(id){
 const box=$('workspaceRestorePreview');box.hidden=false;box.textContent='Preparing restore preview…';
 try{const d=await api(`/api/build/snapshots/${encodeURIComponent(id)}/restore/preview`,{method:'POST'});box.innerHTML=`<b>Restore preview · ${esc(d.id)}</b><p class="hint">${esc(d.note)}</p>`+(d.changes||[]).map(x=>`<div class="taskrow"><div><b>${esc(x.action)} · ${esc(x.path)}</b></div></div>`).join('')+`<div class="workspace-actions"><button class="primary" onclick="approveWorkspaceRestore('${esc(d.id)}')">Approve restore</button><button class="subtle" onclick="denyWorkspaceRestore('${esc(d.id)}')">Deny</button></div>`}
 catch(e){box.textContent=e.message}
}
async function approveWorkspaceRestore(id){if(!confirm('Restore the listed snapshot files? This overwrites changed files after stale-state checks.'))return;try{const d=await api(`/api/build/snapshots/restores/${encodeURIComponent(id)}/approve`,{method:'POST'});$('workspaceDashboardNotice').textContent=`Restore complete: ${d.files_restored} files. Run inspection and approved tests next.`;$('workspaceRestorePreview').hidden=true;await inspectWorkspaceProject();await refreshWorkspaceDashboard()}catch(e){$('workspaceDashboardNotice').textContent=e.message}}
async function denyWorkspaceRestore(id){try{await api(`/api/build/snapshots/restores/${encodeURIComponent(id)}/deny`,{method:'POST'});$('workspaceDashboardNotice').textContent='Restore denied; no files changed.';$('workspaceRestorePreview').hidden=true;await refreshWorkspaceDashboard()}catch(e){$('workspaceDashboardNotice').textContent=e.message}}
async function prepareWorkspaceTestRun(){try{const d=await api('/api/build/tests/runs',{method:'POST',body:JSON.stringify({path:workspacePath()})});$('workspaceDashboardNotice').textContent=`Test run ${d.id} prepared. No code has executed. Review the trusted-project warning, then approve it below.`;await refreshWorkspaceDashboard()}catch(e){$('workspaceDashboardNotice').textContent=e.message}}
async function approveWorkspaceTestRun(id){if(!confirm('Run Python unittest discovery for this trusted project in the constrained disposable copy? This is not a hardened sandbox and may not isolate network access.'))return;try{const d=await api(`/api/build/tests/runs/${encodeURIComponent(id)}/approve`,{method:'POST'});$('workspaceDashboardNotice').textContent=`Test run ${id}: ${d.status}. ${d.summary||d.error||''}`;await refreshWorkspaceDashboard()}catch(e){$('workspaceDashboardNotice').textContent=e.message}}
async function denyWorkspaceTestRun(id){try{await api(`/api/build/tests/runs/${encodeURIComponent(id)}/deny`,{method:'POST'});$('workspaceDashboardNotice').textContent='Test run denied; no code executed.';await refreshWorkspaceDashboard()}catch(e){$('workspaceDashboardNotice').textContent=e.message}}
refreshWorkspaceDashboard();

async function loadCapabilityMap(){
 const box=$('capabilityMap');if(!box)return;
 try{
  const d=await api('/api/models/capability-map');
  if(!d.models?.length){box.innerHTML='<div class="empty">No eligible models yet. Connect a provider and discover explicitly free models first.</div>';return;}
  box.innerHTML=d.models.map(m=>{
   const specialties=(m.specialties||[]).slice(0,4).map(s=>`<span class="tag">${esc(s.category)} · ${s.score}/100 · ${Math.round(s.confidence*100)}% confidence</span>`).join(' ');
   return `<div class="taskrow"><div><b>${esc(m.model_id)} · ${esc(m.provider)}</b><small>Best fit: ${esc(m.best_fit||'Not classified')} · ${esc(m.profile_status)} · ${m.free_eligible?'explicitly free':'paid access enabled'} · tool calling: ${esc(m.tool_calling_status||'unknown')}</small><div>${specialties||'<small>No capability evidence yet; run a benchmark to classify this model.</small>'}</div></div></div>`;
  }).join('')+`<small>${esc(d.evidence_note||'')}</small>`;
 }catch(e){box.textContent=e.message;}
}
async function refreshCreatedAgents(){
 const box=$('createdAgents');if(!box)return;
 try{
  const d=await api('/api/agents/created');specialistAgentCache=d.agents||[];
  if(!d.agents?.length){box.innerHTML='<div class="empty">No specialist agents yet. Connect a provider, discover models, and ensure at least one model is explicitly free.</div>';return;}
  box.innerHTML=d.agents.map(a=>`<div class="taskrow"><div><b>${esc(a.agent_name)} · ${esc(a.category)} · ${esc(a.status)}</b><small>${esc(a.provider_name)} / ${esc(a.model_id)} · score ${Number(a.score).toFixed(1)}</small><small>${esc(a.focus)} · ${esc(a.config?.tool_policy||'text-only')} · tools: ${esc((a.config?.allowed_tools||[]).join(', ')||'none')} · ${esc((a.evidence||[]).join(', '))}</small></div></div>`).join('')+`<small>${d.active} active primary agent(s) · ${d.standby} standby agent(s) · ${d.count} configured profiles. Profiles are generated locally without inference calls.</small>`;
  const select=$('agentMemorySelect');if(select){select.innerHTML=d.agents.filter(a=>a.status!=='inactive').map(a=>`<option value="${esc(a.id)}">${esc(a.agent_name)} · ${esc(a.category)} · ${esc(a.model_id)}</option>`).join('');await loadSpecialistMemory();loadSpecialistToolConfig();}
 }catch(e){box.textContent=e.message;}
}
async function loadSpecialistMemory(){
 const id=$('agentMemorySelect')?.value;if(!id)return;
 try{const project=$('agentMemoryProject').value||'default';const d=await api(`/api/agents/${encodeURIComponent(id)}/memory?project=${encodeURIComponent(project)}`);
 $('agentMemoryList').innerHTML=(d.memories||[]).map(m=>`<div class="taskrow"><div><b>${esc(m.title)} · ${esc(m.kind)}</b><small>${esc(m.content)}</small><small>${esc(m.updated_at||'')}</small></div><button class="danger" onclick="deleteSpecialistMemory('${esc(id)}','${esc(m.id)}')">Delete</button></div>`).join('')||'<div class="empty">No agent-specific memories for this project yet.</div>';
 }catch(e){$('agentMemoryList').textContent=e.message}
}
async function saveSpecialistMemory(){
 const id=$('agentMemorySelect')?.value;if(!id){$('agentMemoryList').textContent='No specialist agent selected.';return}
 const body={project:$('agentMemoryProject').value||'default',kind:$('agentMemoryKind').value,title:$('agentMemoryTitle').value.trim(),content:$('agentMemoryContent').value.trim()};
 try{await api(`/api/agents/${encodeURIComponent(id)}/memory`,{method:'POST',body:JSON.stringify(body)});$('agentMemoryTitle').value='';$('agentMemoryContent').value='';await loadSpecialistMemory()}catch(e){$('agentMemoryList').textContent=e.message}
}
async function deleteSpecialistMemory(agentId,memoryId){
 if(!confirm('Delete this specialist memory?'))return;
 try{const project=$('agentMemoryProject').value||'default';await api(`/api/agents/${encodeURIComponent(agentId)}/memory/${encodeURIComponent(memoryId)}?project=${encodeURIComponent(project)}`,{method:'DELETE'});await loadSpecialistMemory()}catch(e){$('agentMemoryList').textContent=e.message}
}
function loadSpecialistToolConfig(){
 const id=$('agentMemorySelect')?.value;const agent=specialistAgentCache.find(a=>a.id===id);if(!agent)return;
 const cfg=agent.config||{};$('agentToolPolicy').value=cfg.tool_policy||'text-only';$('agentToolCallLimit').value=String(cfg.max_tool_calls||0);
 const tools=cfg.allowed_tools||[];$('agentToolList').checked=tools.includes('workspace_list');$('agentToolRead').checked=tools.includes('workspace_read');$('agentToolWrite').checked=tools.includes('workspace_write');
 $('agentToolConfigNotice').textContent=`${cfg.tool_policy||'text-only'} · ${tools.length} permitted tool(s). Native tools require verified capability.`;
}
async function saveSpecialistToolConfig(){
 const id=$('agentMemorySelect')?.value;if(!id)return;
 const policy=$('agentToolPolicy').value;const allowed=['agentToolList','agentToolRead','agentToolWrite'].filter(x=>$(x).checked).map(x=>({agentToolList:'workspace_list',agentToolRead:'workspace_read',agentToolWrite:'workspace_write'}[x]));
 const body={tool_policy:policy,allowed_tools:policy==='text-only'?[]:allowed,max_tool_calls:Number($('agentToolCallLimit').value)};
 try{const d=await api(`/api/agents/${encodeURIComponent(id)}/config`,{method:'PATCH',body:JSON.stringify(body)});$('agentToolConfigNotice').textContent=`Saved: ${d.config.tool_policy}; tools: ${(d.config.allowed_tools||[]).join(', ')||'none'}.`;await refreshCreatedAgents()}catch(e){$('agentToolConfigNotice').textContent=e.message}
}
$('agentMemorySelect')?.addEventListener('change',()=>{loadSpecialistMemory();loadSpecialistToolConfig()});
$('agentMemoryProject')?.addEventListener('change',loadSpecialistMemory);

loadCapabilityMap();
refreshCreatedAgents();
