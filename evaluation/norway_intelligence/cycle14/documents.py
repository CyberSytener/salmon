"""Synthetic XML writer. Never imported by the adapters."""
SAF="urn:StandardAuditFile-Taxation-Financial:NO"
CAM="urn:iso:std:iso:20022:tech:xsd:camt.053.001.08"
UBL="urn:oasis:names:specification:ubl:schema:xsd:"
CUSTOM="urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0"
PROFILE="urn:fdc:peppol.eu:2017:poacc:billing:01:1.0"
def org(stem):
    digit=(-sum(int(d)*w for d,w in zip(stem,[3,2,7,6,5,4,3,2])))%11
    assert digit<10
    return stem+str(digit)
SELL=org("99000001")
BUY=org("99000002")
def billing(ref,credit=False):
    tag="CreditNote" if credit else "Invoice"
    net,tax,total=("20.00","5.00","25.00") if credit else ("100.00","25.00","125.00")
    def party(role,id):
        register='<a:PartyTaxScheme><b:CompanyID>Foretaksregisteret</b:CompanyID><a:TaxScheme><b:ID>TAX</b:ID></a:TaxScheme></a:PartyTaxScheme>' if role=="Supplier" else ""
        return f'''<a:Accounting{role}Party><a:Party><b:EndpointID schemeID="0192">{id}</b:EndpointID>
<a:PostalAddress><b:StreetName>Testgata</b:StreetName><b:CityName>Testby</b:CityName><b:PostalZone>0001</b:PostalZone><a:Country><b:IdentificationCode>NO</b:IdentificationCode></a:Country></a:PostalAddress>
<a:PartyTaxScheme><b:CompanyID>NO{id}MVA</b:CompanyID><a:TaxScheme><b:ID>VAT</b:ID></a:TaxScheme></a:PartyTaxScheme>
{register}<a:PartyLegalEntity><b:RegistrationName>TEST {role}</b:RegistrationName><b:CompanyID schemeID="0192">{id}</b:CompanyID></a:PartyLegalEntity></a:Party></a:Accounting{role}Party>'''
    due="" if credit else "<b:DueDate>2026-12-15</b:DueDate>"
    linked=f"<a:BillingReference><a:InvoiceDocumentReference><b:ID>{ref}</b:ID></a:InvoiceDocumentReference></a:BillingReference>" if credit else ""
    cat="<b:ID>S</b:ID><b:Percent>25</b:Percent><a:TaxScheme><b:ID>VAT</b:ID></a:TaxScheme>"
    qty="CreditedQuantity" if credit else "InvoicedQuantity"
    return f'''<{tag} xmlns="{UBL}{tag}-2" xmlns:a="{UBL}CommonAggregateComponents-2" xmlns:b="{UBL}CommonBasicComponents-2">
<b:CustomizationID>{CUSTOM}</b:CustomizationID><b:ProfileID>{PROFILE}</b:ProfileID><b:ID>{"CN-"+ref if credit else ref}</b:ID><b:IssueDate>2026-12-03</b:IssueDate>{due}
<b:{tag}TypeCode>{"381" if credit else "380"}</b:{tag}TypeCode><b:DocumentCurrencyCode>NOK</b:DocumentCurrencyCode><b:BuyerReference>TEST-ORDER</b:BuyerReference>{linked}
{party("Supplier",SELL)}{party("Customer",BUY)}
<a:TaxTotal><b:TaxAmount currencyID="NOK">{tax}</b:TaxAmount><a:TaxSubtotal><b:TaxableAmount currencyID="NOK">{net}</b:TaxableAmount><b:TaxAmount currencyID="NOK">{tax}</b:TaxAmount><a:TaxCategory>{cat}</a:TaxCategory></a:TaxSubtotal></a:TaxTotal>
<a:LegalMonetaryTotal><b:LineExtensionAmount currencyID="NOK">{net}</b:LineExtensionAmount><b:TaxExclusiveAmount currencyID="NOK">{net}</b:TaxExclusiveAmount><b:TaxInclusiveAmount currencyID="NOK">{total}</b:TaxInclusiveAmount><b:PayableAmount currencyID="NOK">{total}</b:PayableAmount></a:LegalMonetaryTotal>
<a:{tag}Line><b:ID>1</b:ID><b:{qty} unitCode="C62">1</b:{qty}><b:LineExtensionAmount currencyID="NOK">{net}</b:LineExtensionAmount><a:Item><b:Name>Testvare</b:Name><a:ClassifiedTaxCategory>{cat}</a:ClassifiedTaxCategory></a:Item><a:Price><b:PriceAmount currencyID="NOK">{net}</b:PriceAmount></a:Price></a:{tag}Line></{tag}>'''

def camt(ref,value="125.00"):
    def ident(id):
        return f"<Id><OrgId><Othr><Id>{id}</Id></Othr></OrgId></Id>"
    return f'''<Document xmlns="{CAM}"><BkToCstmrStmt><GrpHdr><MsgId>MSG-{ref}</MsgId><CreDtTm>2026-12-22T10:00:00</CreDtTm></GrpHdr>
<Stmt><Id>ST-{ref}</Id><Acct><Id><Othr><Id>TEST-BANK</Id></Othr></Id><Ccy>NOK</Ccy><Ownr>{ident(SELL)}</Ownr></Acct>
<Bal><Tp><CdOrPrtry><Cd>CLBD</Cd></CdOrPrtry></Tp><Amt Ccy="NOK">{value}</Amt><CdtDbtInd>CRDT</CdtDbtInd><Dt><Dt>2026-12-22</Dt></Dt></Bal>
<Ntry><NtryRef>PAY-{ref}</NtryRef><Amt Ccy="NOK">{value}</Amt><CdtDbtInd>CRDT</CdtDbtInd><Sts><Cd>BOOK</Cd></Sts><BookgDt><Dt>2026-12-22</Dt></BookgDt>
<BkTxCd><Domn><Cd>PMNT</Cd><Fmly><Cd>RCDT</Cd><SubFmlyCd>DMCT</SubFmlyCd></Fmly></Domn></BkTxCd>
<NtryDtls><TxDtls><Amt Ccy="NOK">{value}</Amt><CdtDbtInd>CRDT</CdtDbtInd><RltdPties><Dbtr><Pty>{ident(BUY)}</Pty></Dbtr></RltdPties>
<RmtInf><Strd><RfrdDocInf><Tp><CdOrPrtry><Cd>CINV</Cd></CdOrPrtry></Tp><Nb>{ref}</Nb></RfrdDocInf></Strd></RmtInf></TxDtls></NtryDtls></Ntry></Stmt></BkToCstmrStmt></Document>'''

def saft(ref):
    def account(id,side):
        return f"<Account><AccountID>{id}</AccountID><AccountDescription>Test {id}</AccountDescription><GroupingCategory>RegnskapNorge</GroupingCategory><GroupingCode>{id}</GroupingCode><AccountType>GL</AccountType><Opening{side}Balance>0.00</Opening{side}Balance><Closing{side}Balance>125.00</Closing{side}Balance></Account>"
    def line(n,id,side):
        return f"<Line><RecordID>{n}</RecordID><AccountID>{id}</AccountID><SourceDocumentID>{ref}</SourceDocumentID><Description>Testpost</Description><{side}Amount><Amount>125.00</Amount></{side}Amount></Line>"
    return f'''<AuditFile xmlns="{SAF}"><Header><AuditFileVersion>1.30</AuditFileVersion><AuditFileCountry>NO</AuditFileCountry><AuditFileDateCreated>2026-12-31</AuditFileDateCreated>
<SoftwareCompanyName>Test</SoftwareCompanyName><SoftwareID>Test</SoftwareID><SoftwareVersion>1</SoftwareVersion><Company><RegistrationNumber>{SELL}</RegistrationNumber><Name>TEST AS</Name><Contact><ContactPerson><FirstName>Test</FirstName><LastName>Person</LastName></ContactPerson><Telephone>00000000</Telephone></Contact></Company>
<DefaultCurrencyCode>NOK</DefaultCurrencyCode><SelectionCriteria><SelectionStartDate>2026-12-01</SelectionStartDate><SelectionEndDate>2026-12-31</SelectionEndDate></SelectionCriteria><TaxAccountingBasis>A</TaxAccountingBasis></Header>
<MasterFiles><GeneralLedgerAccounts>{account("1500","Debit")}{account("3000","Credit")}</GeneralLedgerAccounts></MasterFiles>
<GeneralLedgerEntries><NumberOfEntries>1</NumberOfEntries><TotalDebit>125.00</TotalDebit><TotalCredit>125.00</TotalCredit><Journal><JournalID>GL</JournalID><Description>Testbok</Description><Type>GL</Type><Transaction>
<TransactionID>TX-{ref}</TransactionID><Period>12</Period><PeriodYear>2026</PeriodYear><TransactionDate>2026-12-03</TransactionDate><Description>Test</Description><SystemEntryDate>2026-12-03</SystemEntryDate><GLPostingDate>2026-12-03</GLPostingDate>
{line("1","1500","Debit")}{line("2","3000","Credit")}</Transaction></Journal></GeneralLedgerEntries></AuditFile>'''
