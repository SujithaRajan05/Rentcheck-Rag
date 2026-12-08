# Fixed Notice Templates Review (English & Tamil)

For review by a law student and a Tamil speaker. Generated verbatim from `app/api/notices.py`.

## Hard-Coded Limits Audit

- `repair_request`: EN placeholders=['agreement_date', 'date', 'issue_details', 'landlord_name', 'premises_address', 'requested_days', 'tenant_name'] | TA placeholders=['agreement_date', 'date', 'issue_details', 'landlord_name', 'premises_address', 'requested_days', 'tenant_name'] | match=True
- `deposit_refund`: EN placeholders=['date', 'deposit_amount', 'landlord_name', 'notes', 'premises_address', 'tenant_name', 'vacate_date'] | TA placeholders=['date', 'deposit_amount', 'landlord_name', 'notes', 'premises_address', 'tenant_name', 'vacate_date'] | match=True
- `vacate_notice`: EN placeholders=['date', 'landlord_name', 'notes', 'premises_address', 'tenant_name', 'vacate_date'] | TA placeholders=['date', 'landlord_name', 'notes', 'premises_address', 'tenant_name', 'vacate_date'] | match=True
- `rent_receipt_request`: EN placeholders=['date', 'landlord_name', 'payment_mode', 'premises_address', 'rent_amount', 'rent_period', 'tenant_name'] | TA placeholders=['date', 'landlord_name', 'payment_mode', 'premises_address', 'rent_amount', 'rent_period', 'tenant_name'] | match=True
- `essential_service_restoration`: EN placeholders=['date', 'landlord_name', 'premises_address', 'service_details', 'tenant_name'] | TA placeholders=['date', 'landlord_name', 'premises_address', 'service_details', 'tenant_name'] | match=True

Confirmed: no rupee amounts, notice periods, or day limits exist outside `{...}` user-supplied placeholders (only statutory Act title/year `2017`, amending Act numbers `39 of 2018`, and cited Section numbers appear).

---
## 1. `repair_request`
- **Citations:** ['tn-tenancy-2017-s15', 'tn-tenancy-2018-a39-s13', 'tn-tenancy-2022-a19-s4']
- **Subject (EN):** Written Request for Necessary Repairs (Section 15)
- **Subject (TA):** அத்தியாவசிய பழுதுபார்ப்புக்கான எழுத்துப்பூர்வ கோரிக்கை (பிரிவு 15)

### English Template
```text
Date: {date}
To: {landlord_name}
Premises: {premises_address}

Subject: Request to carry out required repairs

Dear {landlord_name},

I am the tenant residing at {premises_address} under our tenancy agreement dated {agreement_date}. The following repair issue requires your attention as per our tenancy agreement and Section 15 of the Tamil Nadu Regulation of Rights and Responsibilities of Landlords and Tenants Act, 2017:
- Issue details: {issue_details}

Kindly arrange for the required repairs within {requested_days} days of this written notice.

Sincerely,
{tenant_name}
```

### Tamil Template
```text
தேதி: {date}
பெறுநர்: {landlord_name} (வீட்டு உரிமையாளர்)
இடம்: {premises_address}

பொருள்: தேவையான பழுதுபார்ப்பு பணிகளை மேற்கொள்ளக் கோருதல் (பிரிவு 15)

மதிப்பிற்குரிய {landlord_name},

{agreement_date} தேதியிட்ட வாடகை ஒப்பந்தத்தின் கீழ் {premises_address} முகவரியில் குடியிருக்கும் குத்தகைதாரர் நான். நமது வாடகை ஒப்பந்தம் மற்றும் தமிழ்நாடு நிலக்கிழார் மற்றும் குத்தகைதாரர் உரிமைகள் மற்றும் பொறுப்புகள் ஒழுங்குமுறைச் சட்டம், 2017-ன் பிரிவு 15-ன்படி கீழ்க்காணும் பழுதுபார்ப்புப் பணியை மேற்கொள்ளக் கேட்டுக்கொள்கிறேன்:
- பழுது விவரம்: {issue_details}

இந்த எழுத்துப்பூர்வ அறிவிப்பு கிடைத்த {requested_days} நாட்களுக்குள் தேவையான பழுதுபார்ப்புப் பணிகளை செய்து தருமாறு கேட்டுக்கொள்கிறேன்.

இப்படிக்கு,
{tenant_name}
```

---
## 2. `deposit_refund`
- **Citations:** ['tn-tenancy-2017-s11', 'tn-tenancy-2018-a39-s9']
- **Subject (EN):** Request for Refund of Security Deposit on Handing Over Possession (Section 11)
- **Subject (TA):** வீட்டை ஒப்படைக்கும் போது பாதுகாப்பு வைப்புத் தொகையைத் திரும்பக் கோருதல் (பிரிவு 11)

### English Template
```text
Date: {date}
To: {landlord_name}
Premises: {premises_address}

Subject: Refund of security deposit

Dear {landlord_name},

I am vacating and handing over vacant possession of {premises_address} on {vacate_date}. Please refund the security deposit amount of {deposit_amount}, after making due deduction of any verified liability, as referenced under Section 11 of the Tamil Nadu Regulation of Rights and Responsibilities of Landlords and Tenants Act, 2017 (as amended by Tamil Nadu Act 39 of 2018).

Details / notes: {notes}

Sincerely,
{tenant_name}
```

### Tamil Template
```text
தேதி: {date}
பெறுநர்: {landlord_name} (வீட்டு உரிமையாளர்)
இடம்: {premises_address}

பொருள்: பாதுகாப்பு வைப்புத் தொகையைத் திரும்பத் தரக் கோருதல் (பிரிவு 11)

மதிப்பிற்குரிய {landlord_name},

{premises_address} முகவரியில் உள்ள குடியிருப்பை {vacate_date} அன்று காலி செய்து கைவசம் ஒப்படைக்கிறேன். தமிழ்நாடு நிலக்கிழார் மற்றும் குத்தகைதாரர் உரிமைகள் மற்றும் பொறுப்புகள் ஒழுங்குமுறைச் சட்டம், 2017 (தமிழ்நாடு சட்டம் 39 / 2018 மூலம் திருத்தப்பட்டவாறு) பிரிவு 11-ன் கீழ், சரிபார்க்கப்பட்ட நிலுவைத் தொகை ஏதேனும் இருப்பின் அதைக் கழித்த பிறகு, பாதுகாப்பு வைப்புத் தொகையான {deposit_amount}-ஐத் திரும்ப வழங்கக் கேட்டுக்கொள்கிறேன்.

குறிப்புகள்: {notes}

இப்படிக்கு,
{tenant_name}
```

---
## 3. `vacate_notice`
- **Citations:** ['tn-tenancy-2017-s29']
- **Subject (EN):** Written Notice of Giving Up Possession (Section 29)
- **Subject (TA):** குடியிருப்பைக் காலி செய்வதற்கான எழுத்துப்பூர்வ அறிவிப்பு (பிரிவு 29)

### English Template
```text
Date: {date}
To: {landlord_name}
Premises: {premises_address}

Subject: Notice of intention to vacate premises

Dear {landlord_name},

Please treat this as written notice that I intend to give up possession of the premises at {premises_address} on {vacate_date}, in accordance with our tenancy agreement and Section 29 of the Tamil Nadu Regulation of Rights and Responsibilities of Landlords and Tenants Act, 2017.

Additional notes: {notes}

Sincerely,
{tenant_name}
```

### Tamil Template
```text
தேதி: {date}
பெறுநர்: {landlord_name} (வீட்டு உரிமையாளர்)
இடம்: {premises_address}

பொருள்: குடியிருப்பைக் காலி செய்து ஒப்படைப்பதற்கான அறிவிப்பு (பிரிவு 29)

மதிப்பிற்குரிய {landlord_name},

நமது வாடகை ஒப்பந்தம் மற்றும் தமிழ்நாடு நிலக்கிழார் மற்றும் குத்தகைதாரர் உரிமைகள் மற்றும் பொறுப்புகள் ஒழுங்குமுறைச் சட்டம், 2017-ன் பிரிவு 29-ன்படி, {premises_address} முகவரியில் உள்ள குடியிருப்பை {vacate_date} அன்று காலி செய்து கைவசம் ஒப்படைக்க உள்ளேன் என்பதை இந்த எழுத்துப்பூர்வ அறிவிப்பு மூலம் தெரிவிக்கிறேன்.

கூடுதல் குறிப்புகள்: {notes}

இப்படிக்கு,
{tenant_name}
```

---
## 4. `rent_receipt_request`
- **Citations:** ['tn-tenancy-2017-s13', 'tn-tenancy-2018-a39-s11']
- **Subject (EN):** Request for Written Receipt for Rent Paid (Section 13)
- **Subject (TA):** செலுத்திய வாடகைக்கான எழுத்துப்பூர்வ ரசீது கோரிக்கை (பிரிவு 13)

### English Template
```text
Date: {date}
To: {landlord_name}
Premises: {premises_address}

Subject: Request for written rent receipt

Dear {landlord_name},

I have paid rent of {rent_amount} for the period {rent_period} via {payment_mode}. Under Section 13 of the Tamil Nadu Regulation of Rights and Responsibilities of Landlords and Tenants Act, 2017 (as amended by Act 39 of 2018), kindly provide a written signed receipt acknowledging this payment.

Sincerely,
{tenant_name}
```

### Tamil Template
```text
தேதி: {date}
பெறுநர்: {landlord_name} (வீட்டு உரிமையாளர்)
இடம்: {premises_address}

பொருள்: வாடகை செலுத்தியதற்கான எழுத்துப்பூர்வ ரசீது வழங்கக் கோருதல் (பிரிவு 13)

மதிப்பிற்குரிய {landlord_name},

{rent_period} காலத்திற்குரிய வாடகைத் தொகையான {rent_amount}-ஐ {payment_mode} வழியாகச் செலுத்தியுள்ளேன். தமிழ்நாடு நிலக்கிழார் மற்றும் குத்தகைதாரர் உரிமைகள் மற்றும் பொறுப்புகள் ஒழுங்குமுறைச் சட்டம், 2017 (சட்டம் 39 / 2018 மூலம் திருத்தப்பட்டவாறு) பிரிவு 13-ன் கீழ், இத்தொகை பெற்றதற்கான கையொப்பமிட்ட எழுத்துப்பூர்வ ரசீதை வழங்குமாறு கேட்டுக்கொள்கிறேன்.

இப்படிக்கு,
{tenant_name}
```

---
## 5. `essential_service_restoration`
- **Citations:** ['tn-tenancy-2017-s20', 'tn-tenancy-2018-a39-s14']
- **Subject (EN):** Request to Restore Essential Supply or Service (Section 20)
- **Subject (TA):** அத்தியாவசிய விநியோகம் அல்லது சேவையை மீட்டமைக்கக் கோருதல் (பிரிவு 20)

### English Template
```text
Date: {date}
To: {landlord_name}
Premises: {premises_address}

Subject: Restoration of essential supply or service

Dear {landlord_name},

The following essential supply or service to {premises_address} has been interrupted or withheld: {service_details}. Under Section 20 of the Tamil Nadu Regulation of Rights and Responsibilities of Landlords and Tenants Act, 2017, essential services may not be cut off or withheld without just and sufficient cause. Kindly restore the service immediately.

Sincerely,
{tenant_name}
```

### Tamil Template
```text
தேதி: {date}
பெறுநர்: {landlord_name} (வீட்டு உரிமையாளர்)
இடம்: {premises_address}

பொருள்: அத்தியாவசிய விநியோகம் அல்லது சேவையை உடனடியாக மீட்டமைக்கக் கோருதல் (பிரிவு 20)

மதிப்பிற்குரிய {landlord_name},

{premises_address} முகவரியில் உள்ள குடியிருப்பிற்கான கீழ்க்காணும் அத்தியாவசிய விநியோகம் அல்லது சேவை நிறுத்தப்பட்டுள்ளது: {service_details}. தமிழ்நாடு நிலக்கிழார் மற்றும் குத்தகைதாரர் உரிமைகள் மற்றும் பொறுப்புகள் ஒழுங்குமுறைச் சட்டம், 2017-ன் பிரிவு 20-ன் கீழ், நியாயமான மற்றும் போதுமான காரணமின்றி அத்தியாவசிய சேவைகள் துண்டிக்கப்படவோ நிறுத்தப்படவோ கூடாது. எனவே இச்சேவையை உடனடியாக மீட்டமைக்குமாறு கேட்டுக்கொள்கிறேன்.

இப்படிக்கு,
{tenant_name}
```
