import type {ReactNode} from 'react';
import bank from '../../../data/training_forms/opt1.json';

type Form=Record<string,string>;
const forms:Record<string,Form>=bank;
const names:Record<string,string>={
  'Intent ID':'意图标识','Issuer/Owner':'发起方','Intent Priority':'优先级','Intent type':'意图类型',
  'Intent Description':'意图描述',Object:'业务对象',Constraint:'约束条件',target:'目标要求',
};

export function trainingForm(id:string,text:string){
  const form=forms[id];
  return form?.['Intent Description']===text?form:undefined;
}

export function withForm<T extends {id:string;group_id?:string;input?:{text:string}}>(item:T){
  const form=item.input&&trainingForm(item.group_id??item.id,item.input.text);
  return form?{...item,input:{...item.input,input_modality:'semi_structured_3gpp_opt1',user_turn1_structured_opt1:form}}:item;
}

export function RequestPreview({id,text}:{id:string;text:string}){
  const form=trainingForm(id,text);
  if(!form)return <p className="text-xs leading-5 mt-2">{text}</p>;
  return <span className="block mt-2 text-xs leading-5">
    <span className="font-semibold whitespace-pre-line">{form.Object}</span>
    <span className="block whitespace-pre-line text-[var(--muted)]">{form.target}</span>
  </span>;
}

export function TrainingForm({id,text,highlight}:{id:string;text:string;highlight?:ReactNode}){
  const form=trainingForm(id,text);
  if(!form)return null;
  return <div className="min-w-0">
    <div className="flex items-center gap-2 mb-2"><b>半结构化输入</b><span className="pill pill-blue">3GPP Option 1</span></div>
    <table aria-label="半结构化输入" className="data-table border w-full table-fixed" style={{borderColor:'var(--border)'}}>
      <tbody>{Object.entries(form).map(([key,value])=><tr key={key}>
        <th scope="row" className="text-left w-32 sm:w-44 px-3 py-2 align-top" style={{background:'var(--sub)'}}>
          <span className="block text-xs">{names[key]}</span>
          <small className="font-mono text-[var(--muted)] font-normal">{key}</small>
        </th>
        <td className="break-words" style={{whiteSpace:'normal'}}>
          {key==='Intent Description'?(highlight??<div className="flex flex-wrap gap-1.5">{value.split(/[；;]/).filter(Boolean).map((v,i)=>
            <span className="rounded border border-[var(--border)] px-2 py-1 text-xs" key={i}>{v}</span>)}</div>):
            value.split('\n').map((v,i)=><div className="leading-6" key={i}>{v}</div>)}
        </td>
      </tr>)}</tbody>
    </table>
  </div>;
}
