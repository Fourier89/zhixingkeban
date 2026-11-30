export type TaskInput = {title:string;edition:string;volume:string;unit:string;task_type:string;goal:string;minutes:number;learning_context:string};
export type Task = TaskInput & {id:string;created:string};
export type Activity = {title:string;minutes:number;instruction:string;question:string;check:string};
export type Content = {goal:string;summary:string;activities:Activity[];citations:{document_id:string;quote:string}[];cautions:string[]};
export type Doc = {id:string;title:string;edition:string;volume:string;unit:string;source:string;authorization:string;content:string;status:string};
export type Plan = {id:string;content:Content;status:string;mode:string;workflow:string;sources:Doc[];errors:string[];created:string};
export type Feedback = {id:string;plan_id:string;total:number;valid:number;achieved:number;evidence:string;observation:string};
export type Run = {id:string;status:string;error?:string};
export type Workspace = {task:Task;plans:Plan[];feedbacks:Feedback[];runs:Run[]};
export type User = {username:string;role:string;mode:string};
export async function api<T>(path:string, method='GET', data?:unknown):Promise<T>{
 const res=await fetch('/api'+path,{method,headers:{'Content-Type':'application/json','X-Requested-With':'zhixing-workbench'},body:data===undefined?undefined:JSON.stringify(data)});
 if(!res.ok){let message='请求失败';try{const error=await res.json();message=typeof error.detail==='string'?error.detail: error.detail?.map((e:{msg:string})=>e.msg).join('；')||message;}catch{ /* response may not be JSON */ }throw new Error(message);}
 return res.json();
}
export const initialTask:TaskInput={title:'雨后的花园 · 读出景物特点',edition:'自拟演示资料',volume:'演示',unit:'观察与表达',task_type:'阅读理解',goal:'结合具体词句说明景物的特点，并说清理由',minutes:40,learning_context:'部分回答只有“很美”，没有指出文本中的词句依据。'};
