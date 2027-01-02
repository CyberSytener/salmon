"""Namespace-qualified, occurrence-specific fields. Only a pinned single-document profile is eligible."""
import csv
import hashlib
import json
from validation import ROOT,NS,KINDS,E,need,parse,validated

CUSTOM="urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0"
PROFILE="urn:fdc:peppol.eu:2017:poacc:billing:01:1.0"
def sha(data):
    return hashlib.sha256(data).hexdigest()

def shape(node):
    return [node.tag,sorted(node.attrib),[shape(c) for c in node if isinstance(c.tag,str)]]

def prefixed(node):
    q=E.QName(node)
    return next(p for p,u in NS.items() if u==q.namespace)+":"+q.localname

def absolute(node):
    steps=[]
    while node is not None:
        pos=1+sum(1 for p in node.itersiblings(preceding=True) if p.tag==node.tag)
        steps.append(f"{prefixed(node)}[{pos}]")
        node=node.getparent()
    return "/"+"/".join(reversed(steps))

def paths(kind):
    if kind=="ledger":
        h="s:Header/"
        gl="s:GeneralLedgerEntries/"
        j=gl+"s:Journal/"
        t=j+"s:Transaction/"
        a="s:MasterFiles/s:GeneralLedgerAccounts/s:Account"
        l=t+"s:Line"
        return dict(version=h+"s:AuditFileVersion",country=h+"s:AuditFileCountry",entity=h+"s:Company/s:RegistrationNumber",
              currency=h+"s:DefaultCurrencyCode",start=h+"s:SelectionCriteria/s:SelectionStartDate",
              close=h+"s:SelectionCriteria/s:SelectionEndDate",id=t+"s:TransactionID",journal=j+"s:JournalID",
              date=t+"s:TransactionDate",posting=t+"s:GLPostingDate",month=t+"s:Period",year=t+"s:PeriodYear",
              count=gl+"s:NumberOfEntries",total_debit=gl+"s:TotalDebit",total_credit=gl+"s:TotalCredit",
              master=a+"[1]/s:AccountID",other_master=a+"[2]/s:AccountID",opening=a+"[1]/s:OpeningDebitBalance",
              closing=a+"[1]/s:ClosingDebitBalance",other_open=a+"[2]/s:OpeningCreditBalance",other_close=a+"[2]/s:ClosingCreditBalance",
              record=l+"[1]/s:RecordID",other_record=l+"[2]/s:RecordID",account=l+"[1]/s:AccountID",
              contra=l+"[2]/s:AccountID",reference=l+"[1]/s:SourceDocumentID",other_reference=l+"[2]/s:SourceDocumentID",
              amount=l+"[1]/s:DebitAmount/s:Amount",contra_amount=l+"[2]/s:CreditAmount/s:Amount")
    if kind in ("invoice","credit"):
        amt="a:LegalMonetaryTotal/b:PayableAmount"
        end="/a:Party/a:PartyLegalEntity/b:CompanyID"
        m=dict(id="b:ID",date="b:IssueDate",currency="b:DocumentCurrencyCode",amount_currency=amt+"/@currencyID",
               entity="a:AccountingSupplierParty"+end,party="a:AccountingCustomerParty"+end,amount=amt,
               customization="b:CustomizationID",profile="b:ProfileID",type="b:InvoiceTypeCode" if kind=="invoice" else "b:CreditNoteTypeCode")
        if kind=="credit":
            m["reference"]="a:BillingReference/a:InvoiceDocumentReference/b:ID"
        else:
            m["due"]="b:DueDate"
        return m
    st="c:BkToCstmrStmt/c:Stmt/"
    ent=st+"c:Ntry/"
    tx=ent+"c:NtryDtls/c:TxDtls/"
    ref=tx+"c:RmtInf/c:Strd/c:RfrdDocInf/"
    org="c:Id/c:OrgId/c:Othr/c:Id"
    return dict(msg="c:BkToCstmrStmt/c:GrpHdr/c:MsgId",statement=st+"c:Id",id=ent+"c:NtryRef",account=st+"c:Acct/c:Id/c:Othr/c:Id",
                account_currency=st+"c:Acct/c:Ccy",entity=st+"c:Acct/c:Ownr/"+org,party=tx+"c:RltdPties/c:Dbtr/c:Pty/"+org,
                date=ent+"c:BookgDt/c:Dt",amount=ent+"c:Amt",currency=ent+"c:Amt/@Ccy",tx_amount=tx+"c:Amt",
                tx_currency=tx+"c:Amt/@Ccy",direction=ent+"c:CdtDbtInd",tx_direction=tx+"c:CdtDbtInd",
                status=ent+"c:Sts/c:Cd",reference=ref+"c:Nb",type=ref+"c:Tp/c:CdOrPrtry/c:Cd")

def xml_document(p,shapes,log,out):
    data=p.read_bytes()
    kind,root=validated(data,log)
    need(shape(root)==shapes[kind],"outside supported element/attribute profile")
    if kind in ("invoice","credit"):
        ids=root.xpath("a:AccountingSupplierParty/a:Party/a:PartyLegalEntity/b:CompanyID | a:AccountingCustomerParty/a:Party/a:PartyLegalEntity/b:CompanyID",namespaces=NS)
        need(len(ids)==2 and all(v.get("schemeID")=="0192" for v in ids),"unsupported legal identifier scheme")
    result={}
    for key,selector in paths(kind).items():
        vals=root.xpath(selector,namespaces=NS)
        need(len(vals)==1,"missing or ambiguous "+key)
        v=vals[0]
        if isinstance(v,E._Element):
            path=absolute(v); raw=v.text
        else:
            path=absolute(v.getparent())+"/@"+v.attrname;raw=str(v)
        need(isinstance(raw,str) and raw and raw==raw.strip(),"empty or noncanonical field")
        result[key]=raw
        out[key]=dict(file=p.name,sha256=sha(data),path=path,raw=raw)
    return kind,result

def manual_documents(p,out):
    docs={}
    digest=sha(p.read_bytes())
    with p.open(encoding="utf8",newline="") as f:
        for n,row in enumerate(csv.DictReader(f),2):
            name,kind,k,v=(row[x] for x in ("document","kind","field","value"))
            prev,fields=docs.setdefault(name,(kind,{}))
            need(kind==prev and k not in fields,"duplicate manual field")
            fields[k]=v
            out.setdefault(name,{})[k]=dict(file=p.name,sha256=digest,row=n,field="value",raw=v)
    return docs
