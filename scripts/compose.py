"""Build ordered manuscript sections with verified source locations and numbered citations."""
from pathlib import Path
import argparse,re,sys,unicodedata
sys.dont_write_bytecode=True
from paperio import load,require,folder,encode,separated,save_text
from manuscript import fetch
PAT=re.compile(r"\[\[cite:([^\[\]\n]+)\]\]")
def text(d,k):
    s=d.get(k)
    require(type(s)is str and s.strip(),f'缺少非空文本 {k}')
    return s
def identifier(d):
    s=text(d,'id')
    require(s.strip()==s and ','not in s and ']'not in s and '\n'not in s,'编号不可有逗号、右方括号或换行')
    return s
def locations(item,index):
    result=[]
    for v in item.get('anchors',[]):
        n=v.get('n');q=text(v,'q')
        require(type(n)is int and 1<=n<=len(index),'核对段落编号')
        r=index[n-1]
        require(r['id']==n and q in r['text']and r['file']!='task.md',f'第 {n} 段原文未匹配')
        result.append(dict(n=n,file=r['file'],where=r['loc'],quote=q))
    return result
def build(plan,index):
    title=text(plan,'title')
    records={};seen_doi={};pending=[];order=[];uses=[]
    for rec in plan.get('library',[]):
        k=identifier(rec)
        require(k not in records,'重复文献编号 '+k)
        raw_doi=rec.get('doi')or rec.get('DOI')or ''
        require(type(raw_doi)is str,'请核对文献 DOI '+k)
        doi=re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)','',raw_doi.strip(),flags=re.I).casefold()
        if doi:
            if doi in seen_doi:pending.append('同一 DOI 需确认版本 '+seen_doi[doi]+' / '+k)
            seen_doi[doi]=k
        records[k]=dict(raw=rec,entry=text(rec,'entry'),evidence=locations(rec,index))
    sections=[];parts=['# '+title,''];visited=set();last=None
    require(type(plan.get('sections'))is list and plan['sections'],'正文为空')
    for draft in plan['sections']:
        sid=identifier(draft);require(sid not in visited,'段落编号重复 '+sid);visited.add(sid)
        seg=text(draft,'text')
        require(seg.count('[[cite:')==len(list(PAT.finditer(seg))),'引用标记未闭合 '+sid)
        refs=[]
        def cite(mt):
            ids=[x.strip()for x in mt[1].split(',')]
            require(len(set(ids))==len(ids),'同一引用点文献重复 '+sid)
            tags=[]
            for rid in ids:
                require(rid in records,'文献库缺少 '+rid)
                if rid not in order:order.append(rid)
                num=order.index(rid)+1
                refs.append(rid);tags.append(str(num))
                uses.append(dict(section=sid,id=rid,number=num,start_in_plan=mt.start()))
            return '['+', '.join(tags)+']'
        para=PAT.sub(cite,seg)
        proof=locations(draft,index)
        if not proof:pending.append(sid+' 的主张需核实出处')
        label=draft.get('heading','')
        if label and label!=last:
            parts+=['## '+label,''];last=label
        parts+=[para,'']
        sections.append(dict(id=sid,heading=label,text=para,anchors=proof,refs=refs,condition=draft.get('condition',''),limits=draft.get('limits','')))
    bib=[]
    if order:
        parts+=['## '+plan.get('reference_title','参考文献'),'']
        for i,k in enumerate(order,1):
            rec=records[k]
            if not rec['evidence']:pending.append(k+' 需回查正式元数据')
            parts+=['['+str(i)+'] '+rec['entry'],'']
            bib.append(dict(number=i,id=k,entry=rec['entry'],evidence=rec['evidence']))
    if plan.get('expected_ids')is not None:
        expected=plan['expected_ids']
        require(type(expected)is list and len(expected)==len(visited)and set(expected)==visited,'必需段落编号与现有段落不一致或重复')
    doc=dict(title=title,sections=sections,references=bib,citations=uses,uncited=[k for k in records if k not in order],pending=pending,gaps=plan.get('gaps',[]))
    return doc,'\n'.join(parts)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan',type=Path);p.add_argument('destination',type=Path)
    p.add_argument('--input',type=Path,default=Path('/input'));p.add_argument('--work',type=Path,default=Path('/app/work'))
    a=p.parse_args()
    separated(a.input,a.work/'evidence',a.destination)
    src=fetch(a.input,a.work/'evidence')
    doc,body=build(load(a.plan),src['rows'])
    dest=folder(a.destination,True)
    outputs=[dest/'manuscript.md',dest/'record.json']
    require(not any(x.exists()or x.is_symlink()for x in outputs),'保留旧版本，请换新目录')
    save_text(outputs[0],body,replace=False)
    save_text(outputs[1],encode(doc,True)+'\n',replace=False)
    require(load(outputs[1])==doc,'回读失败')
    print('段落',len(doc['sections']),'文献',len(doc['references']),'待核查',len(doc['pending']))
    print('内容、方向与结论仍需逐项核实。')
if __name__=='__main__':
    try:main()
    except (KeyError,TypeError,ValueError,OSError,AttributeError)as e:sys.exit('未完成 '+str(e))
