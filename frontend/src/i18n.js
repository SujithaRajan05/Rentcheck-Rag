export const DEFAULT_DISCLAIMER_EN =
  "Disclaimer: RentCheck provides general legal information based on statutory text, not legal advice. Consult a qualified lawyer or your District Legal Services Authority for advice on your situation.";

export const DEFAULT_DISCLAIMER_TA =
  "பொறுப்புத் துறப்பு: RentCheck சட்ட உரையின் அடிப்படையில் பொதுவான சட்டத் தகவலை மட்டுமே வழங்குகிறது; இது சட்ட ஆலோசனை அல்ல. உங்கள் சூழ்நிலைக்குத் தகுதியான வழக்கறிஞர் அல்லது மாவட்ட சட்டப் பணிகள் ஆணையத்தை அணுகவும்.";

export const CLAUSE_TYPE_LABELS = {
  rent_amount: { en: "Rent Amount", ta: "வாடகைத் தொகை" },
  security_deposit: { en: "Security Deposit", ta: "பாதுகாப்பு வைப்புத் தொகை" },
  lock_in: { en: "Lock-in Period", ta: "உறுதிப்படுத்தப்பட்ட காலம்" },
  notice_period: { en: "Notice Period", ta: "அறிவிப்புக் காலம்" },
  eviction: { en: "Eviction / Vacating", ta: "வெளியேற்றம் / காலி செய்தல்" },
  rent_increase: { en: "Rent Increase", ta: "வாடகை உயர்வு" },
  repairs: { en: "Repairs", ta: "பழுதுபார்ப்பு" },
  maintenance: { en: "Maintenance", ta: "பராமரிப்பு" },
  subletting: { en: "Subletting", ta: "உள்வாடகை" },
  other: { en: "Other", ta: "மற்றவை" },
};

export const RISK_STYLES = {
  green: {
    labelEn: "Clear / Aligned",
    labelTa: "தெளிவானது",
    badge: "bg-emerald-100 text-emerald-800 border-emerald-300",
    dot: "bg-emerald-500",
    border: "border-l-emerald-500",
  },
  yellow: {
    labelEn: "Review Carefully",
    labelTa: "கவனிக்க வேண்டியது",
    badge: "bg-amber-100 text-amber-900 border-amber-300",
    dot: "bg-amber-500",
    border: "border-l-amber-500",
  },
  red: {
    labelEn: "High Concern",
    labelTa: "அதிக கவலை",
    badge: "bg-rose-100 text-rose-800 border-rose-300",
    dot: "bg-rose-500",
    border: "border-l-rose-500",
  },
  unknown: {
    labelEn: "Needs Lawyer Check",
    labelTa: "சட்ட சரிபார்ப்பு தேவை",
    badge: "bg-slate-200 text-slate-800 border-slate-300",
    dot: "bg-slate-400",
    border: "border-l-slate-400",
  },
};

export const NOTICE_TEMPLATES = {
  repair_request: {
    labelEn: "Repair Request (Section 15)",
    labelTa: "பழுதுபார்ப்பு கோரிக்கை (பிரிவு 15)",
    fields: [
      { key: "date", labelEn: "Date", labelTa: "தேதி", placeholder: "2026-12-04" },
      { key: "landlord_name", labelEn: "Landlord Name", labelTa: "வீட்டு உரிமையாளர் பெயர்", placeholder: "Landlord Name" },
      { key: "tenant_name", labelEn: "Tenant Name", labelTa: "குத்தகைதாரர் பெயர்", placeholder: "Tenant Name" },
      { key: "premises_address", labelEn: "Premises Address", labelTa: "வீட்டின் முகவரி", placeholder: "Flat / Street / City" },
      { key: "agreement_date", labelEn: "Agreement Date", labelTa: "ஒப்பந்தத் தேதி", placeholder: "2026-01-01" },
      { key: "issue_details", labelEn: "Issue Details", labelTa: "பழுது விவரம்", placeholder: "Leaking bathroom pipe" },
      { key: "requested_days", labelEn: "Requested Days", labelTa: "கோரும் நாட்கள்", placeholder: "7" },
    ],
  },
  deposit_refund: {
    labelEn: "Security Deposit Refund (Section 11)",
    labelTa: "வைப்புத் தொகை திரும்பப் பெறல் (பிரிவு 11)",
    fields: [
      { key: "date", labelEn: "Date", labelTa: "தேதி", placeholder: "2026-12-04" },
      { key: "landlord_name", labelEn: "Landlord Name", labelTa: "வீட்டு உரிமையாளர் பெயர்", placeholder: "Landlord Name" },
      { key: "tenant_name", labelEn: "Tenant Name", labelTa: "குத்தகைதாரர் பெயர்", placeholder: "Tenant Name" },
      { key: "premises_address", labelEn: "Premises Address", labelTa: "வீட்டின் முகவரி", placeholder: "Flat / Street / City" },
      { key: "vacate_date", labelEn: "Vacate Date", labelTa: "காலி செய்யும் தேதி", placeholder: "2026-12-31" },
      { key: "deposit_amount", labelEn: "Deposit Amount", labelTa: "வைப்புத் தொகை", placeholder: "Rs. 45,000" },
      { key: "notes", labelEn: "Notes / Handover Details", labelTa: "குறிப்புகள்", placeholder: "Keys handed over in good condition" },
    ],
  },
  vacate_notice: {
    labelEn: "Notice to Vacate (Section 29)",
    labelTa: "வீட்டைக் காலி செய்யும் அறிவிப்பு (பிரிவு 29)",
    fields: [
      { key: "date", labelEn: "Date", labelTa: "தேதி", placeholder: "2026-12-04" },
      { key: "landlord_name", labelEn: "Landlord Name", labelTa: "வீட்டு உரிமையாளர் பெயர்", placeholder: "Landlord Name" },
      { key: "tenant_name", labelEn: "Tenant Name", labelTa: "குத்தகைதாரர் பெயர்", placeholder: "Tenant Name" },
      { key: "premises_address", labelEn: "Premises Address", labelTa: "வீட்டின் முகவரி", placeholder: "Flat / Street / City" },
      { key: "vacate_date", labelEn: "Planned Vacate Date", labelTa: "காலி செய்யும் தேதி", placeholder: "2026-12-31" },
      { key: "notes", labelEn: "Additional Notes", labelTa: "கூடுதல் குறிப்புகள்", placeholder: "Joint inspection requested" },
    ],
  },
  rent_receipt_request: {
    labelEn: "Rent Receipt Request (Section 13)",
    labelTa: "வாடகை ரசீது கோரிக்கை (பிரிவு 13)",
    fields: [
      { key: "date", labelEn: "Date", labelTa: "தேதி", placeholder: "2026-12-04" },
      { key: "landlord_name", labelEn: "Landlord Name", labelTa: "வீட்டு உரிமையாளர் பெயர்", placeholder: "Landlord Name" },
      { key: "tenant_name", labelEn: "Tenant Name", labelTa: "குத்தகைதாரர் பெயர்", placeholder: "Tenant Name" },
      { key: "premises_address", labelEn: "Premises Address", labelTa: "வீட்டின் முகவரி", placeholder: "Flat / Street / City" },
      { key: "rent_amount", labelEn: "Rent Amount", labelTa: "வாடகைத் தொகை", placeholder: "Rs. 15,000" },
      { key: "rent_period", labelEn: "Rent Period", labelTa: "வாடகை காலம்", placeholder: "November 2026" },
      { key: "payment_mode", labelEn: "Payment Mode", labelTa: "கட்டண முறை", placeholder: "Bank transfer / UPI" },
    ],
  },
  essential_service_restoration: {
    labelEn: "Restore Essential Services (Section 20)",
    labelTa: "அத்தியாவசிய சேவை மீட்பு (பிரிவு 20)",
    fields: [
      { key: "date", labelEn: "Date", labelTa: "தேதி", placeholder: "2026-12-04" },
      { key: "landlord_name", labelEn: "Landlord Name", labelTa: "வீட்டு உரிமையாளர் பெயர்", placeholder: "Landlord Name" },
      { key: "tenant_name", labelEn: "Tenant Name", labelTa: "குத்தகைதாரர் பெயர்", placeholder: "Tenant Name" },
      { key: "premises_address", labelEn: "Premises Address", labelTa: "வீட்டின் முகவரி", placeholder: "Flat / Street / City" },
      { key: "service_details", labelEn: "Service Details", labelTa: "பாதிக்கப்பட்ட சேவை", placeholder: "Water supply disconnected" },
    ],
  },
};

export const UI_STRINGS = {
  en: {
    tagline: "Tamil Nadu Residential Tenancy Assistant (Act 42 of 2017)",
    privacyBadge: "In-memory only — uploads are never stored",
    tabAnalyze: "Agreement Analyzer",
    tabAsk: "Ask Tenancy Law",
    tabNotice: "Draft Notice",
    uploadTitle: "Upload or Paste Your Rent Agreement",
    uploadHint:
      "Supports PDF, TXT, or agreement photos (PNG/JPG). Phone numbers, emails, and 12-digit ID numbers are auto-redacted; review names & addresses before analysis.",
    chooseFile: "Choose Agreement File",
    extractReviewBtn: "Extract & Review Privacy",
    analyzeDirectBtn: "Upload & Analyze Directly",
    analyzeReviewedBtn: "Analyze Reviewed Text",
    orPasteLabel: "Or paste / edit extracted agreement text (verify no names or addresses remain):",
    redactionSummary: "Auto-redacted before LLM",
    clausesTitle: "Analyzed Clauses",
    detailTitle: "Clause Explanation & Statutory Sources",
    selectClausePrompt: "Select a clause on the left to inspect its explanation and retrieved law sections.",
    sourcesTitle: "Cited Law Sections (TN Act 42 of 2017 & Amendments)",
    noCitations: "No verified statutory citations returned for this item.",
    askTitle: "Ask a Question on Tamil Nadu Residential Tenancy Law",
    askPlaceholder: "Example: Can a landlord cut water supply if rent is delayed?",
    askButton: "Ask RentCheck",
    noticeTitle: "Draft a Written Notice (Fixed Templates Only)",
    noticeSubtitle: "Templates use statutory sections only; fill in your factual details below.",
    polishCheckbox: "Polish / translate wording with LLM (uses redacted facts only)",
    generateNoticeBtn: "Generate Draft Notice",
    copyBtn: "Copy Draft",
    copiedBtn: "Copied",
    verifiedBadge: "Human-verified section",
    unverifiedBadge: "Check with a lawyer (unverified raw law record)",
    allFilter: "All",
    emptyAnalysisHint: "Upload a rent agreement or paste text above to view colour-coded clauses and legal sources.",
  },
  ta: {
    tagline: "தமிழ்நாடு குடியிருப்பு வாடகை ஒப்பந்த உதவியாளர் (சட்டம் 42 / 2017)",
    privacyBadge: "நினைவகத்தில் மட்டுமே செயலாக்கம் — கோப்புகள் சேமிக்கப்படாது",
    tabAnalyze: "ஒப்பந்த பகுப்பாய்வு",
    tabAsk: "சட்டக் கேள்விகள்",
    tabNotice: "அறிவிப்பு வரைவு",
    uploadTitle: "உங்கள் வாடகை ஒப்பந்தத்தை பதிவேற்றவும் அல்லது ஒட்டவும்",
    uploadHint:
      "PDF, TXT அல்லது புகைப்படம் (PNG/JPG). தொலைபேசி எண்கள், மின்னஞ்சல் மற்றும் 12-இலக்க அடையாள எண்கள் தானாக மறைக்கப்படும்; பெயர்/முகவரியை நீங்களே சரிபார்க்கவும்.",
    chooseFile: "ஒப்பந்தக் கோப்பைத் தேர்ந்தெடுக்கவும்",
    extractReviewBtn: "உரையைப் பிரித்து தனியுரிமை சரிபார்க்கவும்",
    analyzeDirectBtn: "நேரடியாகப் பகுப்பாய்வு செய்",
    analyzeReviewedBtn: "சரிபார்த்த உரையைப் பகுப்பாய்வு செய்",
    orPasteLabel: "அல்லது பிரித்தெடுத்த உரையைத் திருத்தவும் (பெயர், முகவரி நீக்கப்பட்டதை உறுதிசெய்க):",
    redactionSummary: "தானாக மறைக்கப்பட்ட விவரங்கள்",
    clausesTitle: "பகுப்பாய்வு செய்யப்பட்ட பிரிவுகள்",
    detailTitle: "விளக்கம் மற்றும் சட்ட ஆதாரங்கள்",
    selectClausePrompt: "இடதுபுறத்தில் உள்ள ஒரு பிரிவைத் தேர்ந்தெடுத்து அதன் விளக்கம் மற்றும் சட்டப் பிரிவுகளைப் பார்க்கவும்.",
    sourcesTitle: "மேற்கோள் காட்டப்பட்ட சட்டப் பிரிவுகள்",
    noCitations: "இந்தப் பிரிவுக்குச் சரிபார்க்கப்பட்ட சட்ட மேற்கோள் இல்லை.",
    askTitle: "தமிழ்நாடு குடியிருப்பு வாடகைச் சட்டம் குறித்து கேள்வி கேளுங்கள்",
    askPlaceholder: "உதாரணம்: வாடகை தாமதமானால் வீட்டு உரிமையாளர் தண்ணீரைத் துண்டிக்கலாமா?",
    askButton: "கேள்வி கேளுங்கள்",
    noticeTitle: "எழுத்துப்பூர்வ அறிவிப்பு வரைவு (நிலையான வார்ப்புருக்கள்)",
    noticeSubtitle: "சட்டப் பிரிவுகளுடன் கூடிய நிலையான வார்ப்புருக்கள்; கீழே உங்கள் விவரங்களை உள்ளிடவும்.",
    polishCheckbox: "மொழிநடையை மெருகேற்று / தமிழ் மொழிபெயர்ப்பு சேர்",
    generateNoticeBtn: "அறிவிப்பு வரைவை உருவாக்கு",
    copyBtn: "நகலெடு",
    copiedBtn: "நகலெடுக்கப்பட்டது",
    verifiedBadge: "மனித சரிபார்ப்பு பெற்றது",
    unverifiedBadge: "வழக்கறிஞரிடம் சரிபார்க்கவும்",
    allFilter: "அனைத்தும்",
    emptyAnalysisHint: "வண்ணக் குறியீடுகள் மற்றும் சட்ட ஆதாரங்களைக் காண மேலே ஒப்பந்தத்தைப் பதிவேற்றவும்.",
  },
};

export function pickUiLang(lang) {
  return lang === "ta" ? "ta" : "en";
}
