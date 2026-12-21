"""Customer-facing reply templates with catalogue and store facts inserted as values."""


_LANGUAGE_INDEX = {"English": 0, "Malayalam": 1, "Manglish": 2}

_TEXT = {
    "purchase_interest": (
        "I can check the price, sizes or availability. If you’re ready to order, tell me which item you’d like.",
        "വിലയും സൈസും സ്റ്റോക്കും നോക്കിത്തരാം. ഓർഡർ ചെയ്യാൻ തയ്യാറാണെങ്കിൽ ഏത് ഉൽപ്പന്നമാണ് വേണ്ടതെന്ന് പറയൂ.",
        "Vila, size, stock ellam nokki tharaam. Order cheyyan ready aanengil eth item aanu vendathennu parayoo.",
    ),
    "order_sent_for_review": (
        "I’ve sent your request to our shop team so they can help you complete the purchase. They’ll confirm the order here. You can keep asking me about other products.",
        "ഓർഡർ അഭ്യർത്ഥന കടയിലെ ടീമിന് കൈമാറി. അവർ ഈ ചാറ്റിൽ ഓർഡർ സ്ഥിരീകരിക്കും. വേറെ ഉൽപ്പന്നങ്ങളെക്കുറിച്ചും ഇവിടെ ചോദിക്കാം.",
        "Order request shop teaminu kaimari. Avar ee chatil order confirm cheyyum. Vere productsine kurichum ivide chodikkaam.",
    ),
    "sale_price": (
        '{sale} (was {price})',
        '{sale} (മുമ്പ് {price})',
        '{sale} (munpu {price})',
    ),
    "variant_price_unknown": (
        "price unconfirmed for this option",
        "ഈ ഓപ്ഷന്റെ വില സ്ഥിരീകരിച്ചിട്ടില്ല",
        "Ee optionte vila confirm cheythittilla",
    ),
    "mapped_post": (
        "You shared {name}. Would you like the price or available sizes?",
        "നിങ്ങൾ പങ്കുവെച്ചത് {name} ആണ്. വിലയോ ലഭ്യമായ സൈസുകളോ അറിയണോ?",
        "Ningal share cheythathu {name} aanu. Vilayo available sizes-o ariyano?",
    ),
    "matching_products": (
        'Here are some matching products:',
        'നിങ്ങൾ ചോദിച്ചതിന് യോജിക്കുന്ന ചില ഉൽപ്പന്നങ്ങൾ:',
        'Ningal chodichathinu cherunna products:',
    ),
    "outfit_question": (
        'What type of outfit would you prefer, for example a dress or a shirt and trousers?',
        'ഏത് തരത്തിലുള്ള വസ്ത്രമാണ് വേണ്ടത്? ഡ്രസ്സോ ഷർട്ടും ട്രൗസറുമോ?',
        'Eth type outfit aanu vendathu? Dress aano, atho shirtum trousersum aano?',
    ),
    "closest_photo_matches": (
        'These are the closest catalogue image matches:',
        'ചിത്രവുമായി ഏറ്റവും സാമ്യമുള്ള ഉൽപ്പന്നങ്ങൾ:',
        'Photo-yodu ettavum samyamulla products:',
    ),
    "choose_design": (
        'Which design do you mean? 😊',
        'ഏത് ഡിസൈനാണ് ഉദ്ദേശിച്ചത്? 😊',
        'Eth design aanu uddeshichathu? 😊',
    ),
    "photo_unmatched": (
        "I received your photo 😊 I couldn't confidently match it to the catalogue. Could you send the product name or post link?",
        'ഫോട്ടോ കിട്ടി 😊 കാറ്റലോഗിൽ ഇനം തിരിച്ചറിയാനായില്ല. ഉൽപ്പന്നത്തിന്റെ പേരോ പോസ്റ്റിന്റെ ലിങ്കോ അയക്കാമോ?',
        'Photo kitti 😊 Catalogue-il item thirichariyaan pattiyilla. Product name allenkil post link ayakkamo?',
    ),
    "voice": (
        'I received your voice message 😊 I can’t transcribe voice notes yet. Could you type your question here?',
        'വോയ്സ് മെസേജ് കിട്ടി 😊 അത് എഴുത്തിലേക്ക് മാറ്റാൻ ഇപ്പോൾ കഴിയില്ല. ചോദ്യം ഇവിടെ ടൈപ്പ് ചെയ്യാമോ?',
        'Voice message kitti 😊 Athu text aakkan ippol pattilla. Chodyam ivide type cheyyamo?',
    ),
    "video": (
        'I received your video 😊 Could you share the product name or post link so I can help with the correct details?',
        'വീഡിയോ കിട്ടി 😊 ശരിയായ വിവരങ്ങൾ നോക്കാൻ ഉൽപ്പന്നത്തിന്റെ പേരോ പോസ്റ്റിന്റെ ലിങ്കോ അയക്കാമോ?',
        'Video kitti 😊 Sheriyaaya details nokkaan product name allenkil post link ayakkamo?',
    ),
    "attachment": (
        'I received your attachment 😊 Could you type your question or share the product name?',
        'അറ്റാച്ച്മെന്റ് കിട്ടി 😊 ചോദ്യം ടൈപ്പ് ചെയ്യുകയോ ഉൽപ്പന്നത്തിന്റെ പേര് അയക്കുകയോ ചെയ്യാമോ?',
        'Attachment kitti 😊 Chodyam type cheyyamo, allenkil product name ayakkamo?',
    ),
    "similar_designs": (
        'I found these visually similar catalogue designs:',
        'ചിത്രവുമായി സാമ്യമുള്ള ചില ഡിസൈനുകൾ:',
        'Photo-yodu samyamulla chila designs:',
    ),
    "which_one": (
        'Which one do you mean? 😊',
        'ഇതിൽ ഏതാണെന്ന് പറയാമോ? 😊',
        'Ithil ethaanu uddeshichathu? 😊',
    ),
    "clarify_category": (
        'Are you looking for available styles, a particular size, or the price of a specific item?',
        'ലഭ്യമായ മോഡലുകളാണോ വേണ്ടത്, അതോ ഒരു സൈസോ വിലയോ അറിയണമെന്നാണോ?',
        'Available models aano nokkunnathu, atho oru size-o vilayo ariyanama?',
    ),
    "clarify_item": (
        'Which item should I check? You can send its name, a photo, or the post link.',
        'ഏത് ഉൽപ്പന്നമാണ് നോക്കേണ്ടത്? പേര്, ഫോട്ടോ, അല്ലെങ്കിൽ പോസ്റ്റിന്റെ ലിങ്ക് അയക്കാം.',
        'Eth item aanu check cheyyendathu? Peru, photo, allenkil post link ayakkam.',
    ),
    "clarify_goal": (
        'Could you explain what you’re looking for? I can help with styles, sizes, prices, or delivery.',
        'എന്താണ് അന്വേഷിക്കുന്നത്? മോഡൽ, സൈസ്, വില, ഡെലിവറി എന്നിവ നോക്കിത്തരാം.',
        'Enthaanu nokkunnathu? Model, size, vila, delivery enniva nokki tharaam.',
    ),
    "store_intro": (
        'I’m the shop’s assistant. I can help you find products and check prices, sizes, colours, and availability. What are you looking for?',
        'ഞാൻ കടയുടെ അസിസ്റ്റന്റാണ്. ഉൽപ്പന്നം, വില, സൈസ്, നിറം, സ്റ്റോക്ക് എന്നിവ നോക്കിത്തരാം. എന്താണ് അന്വേഷിക്കുന്നത്?',
        'Njan shopinte assistant aanu. Product, vila, size, colour, stock enniva nokki tharaam. Enthaanu nokkunnathu?',
    ),
    "goodbye": (
        'Thank you for messaging us 😊 Have a lovely day!',
        'മെസേജ് അയച്ചതിന് നന്ദി 😊 നല്ലൊരു ദിവസം ആശംസിക്കുന്നു!',
        'Message ayachathinu nanni 😊 Nalla oru divasam aashamsikkunnu!',
    ),
    "location_missing": (
        'The shop location hasn’t been added yet. You can ask our team to confirm it.',
        'കടയുടെ സ്ഥലം ഇവിടെ ചേർത്തിട്ടില്ല. കടയിലെ ടീമിനോട് ചോദിച്ച് ഉറപ്പാക്കാം.',
        'Shop evideyaanennu ivide add cheythittilla. Shop teaminodu chodichu urappaakkaam.',
    ),
    "delivery_date_unconfirmed": (
        "Please check with the shop team to confirm delivery by your requested date.",
        "നിങ്ങൾ ചോദിച്ച തീയതിക്കുള്ളിൽ എത്തുമോ എന്ന് കടയിലെ ടീമിനോട് ചോദിച്ച് ഉറപ്പാക്കാം.",
        "Ningal chodicha date-inullil ethumo ennu shop teaminodu chodichu urappaakkaam.",
    ),
    "delivery_estimate_missing": (
        'I don’t have a confirmed delivery estimate. You can ask our team to check it for your area.',
        'ഡെലിവറിക്ക് എത്ര ദിവസം എടുക്കുമെന്ന് ഇവിടെ ഉറപ്പിച്ചിട്ടില്ല. നിങ്ങളുടെ സ്ഥലത്തേക്കുള്ള സമയം കടയിലെ ടീമിനോട് ചോദിക്കാം.',
        'Delivery-kku ethra divasam edukkumennu ivide urappichittilla. Ningalude sthalathekku ethra divasam venamennu shop teaminodu chodikkaam.',
    ),
    "hours_missing": (
        "Our working hours haven't been added here yet. Please message the shop directly and the team will confirm. 😊",
        'കടയുടെ പ്രവർത്തന സമയം ഇവിടെ ചേർത്തിട്ടില്ല. കടയിലെ ടീമിനോട് ചോദിച്ച് ഉറപ്പാക്കാം 😊',
        'Shopinte working hours ivide add cheythittilla. Shop teaminodu chodichu urappaakkaam 😊',
    ),
    "clearer_photo": (
        "I couldn't confidently match the photo to a catalogue item. Could you share a clearer photo or the product/post link? 😊",
        'ഫോട്ടോയിലെ ഇനം കാറ്റലോഗിൽ തിരിച്ചറിയാനായില്ല. കുറച്ചുകൂടി വ്യക്തമായ ഫോട്ടോയോ പോസ്റ്റിന്റെ ലിങ്കോ അയക്കാമോ? 😊',
        'Photo-yile item catalogue-il thirichariyaan pattiyilla. Kurachukoodi clear aaya photo-yo post link-o ayakkamo? 😊',
    ),
    "visual_details_mismatch": (
        "These are the closest visual matches, but they don't match every detail in your message:",
        'ചിത്രവുമായി സാമ്യമുള്ള ചില ഇനങ്ങളാണിവ. നിങ്ങൾ പറഞ്ഞ എല്ലാ വിവരങ്ങളും ഇവയുമായി യോജിക്കുന്നില്ല:',
        'Photo-yodu samyamulla items aanu iva. Ningal paranja ella detailsum ivayumaayi match aavunnilla:',
    ),
    "which_to_check": (
        'Which one should I check? 😊',
        'ഏതാണ് നോക്കേണ്ടത്? 😊',
        'Ethaanu check cheyyendathu? 😊',
    ),
    "closest_catalogue": (
        'Here are the closest catalogue matches:',
        'കാറ്റലോഗിൽ ഏറ്റവും യോജിക്കുന്ന ഇനങ്ങൾ:',
        'Catalogue-il ettavum cherunna items:',
    ),
    "ask_choice": (
        "Please tell me which one you mean, and I'll check its details.",
        'ഏതാണ് ഉദ്ദേശിച്ചതെന്ന് പറഞ്ഞാൽ വിവരങ്ങൾ നോക്കിത്തരാം.',
        'Ethaanu uddeshichathennu paranjaal details nokki tharaam.',
    ),
    "ask_name": (
        'Could you share the product name or post link so I can find the right item? 😊',
        'ശരിയായ ഇനം കണ്ടെത്താൻ ഉൽപ്പന്നത്തിന്റെ പേരോ പോസ്റ്റിന്റെ ലിങ്കോ അയക്കാമോ? 😊',
        'Sheriyaaya item kandupidikkaan product name allenkil post link ayakkamo? 😊',
    ),
    "catalogue_empty": (
        "We're updating our catalogue at the moment 😊 Please tell me what type of clothing you're looking for, and I'll check for you.",
        'കാറ്റലോഗ് ഇപ്പോൾ പുതുക്കുകയാണ് 😊 ഏത് തരത്തിലുള്ള വസ്ത്രമാണ് അന്വേഷിക്കുന്നതെന്ന് പറഞ്ഞാൽ നോക്കിത്തരാം.',
        'Catalogue ippol update cheyyukayaanu 😊 Eth type dress aanu nokkunnathennu paranjaal nokki tharaam.',
    ),
    "closest_visual": (
        'These are the closest visual matches:',
        'ചിത്രവുമായി ഏറ്റവും സാമ്യമുള്ള ഇനങ്ങൾ:',
        'Photo-yodu ettavum samyamulla items:',
    ),
    "want_details": (
        'Would you like details about one of these? 😊',
        'ഇതിൽ ഏതെങ്കിലും ഒന്നിനെക്കുറിച്ച് കൂടുതൽ അറിയണോ? 😊',
        'Ithil ethenkilum onninte details ariyanamo? 😊',
    ),
    "end_of_results": (
        "That's all the matching products I found for those filters 😊 Would you like to change the colour, size or budget?",
        'ആ വിവരങ്ങൾക്ക് യോജിക്കുന്ന ഇനങ്ങൾ ഇത്രയാണ് 😊 മറ്റൊരു നിറമോ സൈസോ ബജറ്റോ നോക്കട്ടേ?',
        'Aa filters-inu cherunna products ithrayaanu 😊 Vere colour-o size-o budget-o nokkatte?',
    ),
    "unmatched_items": (
        "I couldn't find a matching item in the catalogue. Would you like to try another product, colour or size? 😊",
        'യോജിക്കുന്ന ഇനം കാറ്റലോഗിൽ കണ്ടെത്താനായില്ല. മറ്റൊരു ഉൽപ്പന്നമോ നിറമോ സൈസോ നോക്കട്ടേ? 😊',
        'Cherunna item catalogue-il kandilla. Vere product-o colour-o size-o nokkatte? 😊',
    ),
    "visual_unconfirmed": (
        "I couldn't confidently match the photo to a catalogue design, so I don't want to guess its price or availability. Could you share a clearer photo or the product/post link? 😊",
        'ഫോട്ടോയിലെ ഉൽപ്പന്നം തിരിച്ചറിയാനായില്ല. വിലയും സ്റ്റോക്കും ഉറപ്പാക്കാൻ വ്യക്തമായ ഫോട്ടോയോ പോസ്റ്റിന്റെ ലിങ്കോ അയക്കാമോ? 😊',
        'Photo-yile product thirichariyaan pattiyilla. Vilayum stockum urappaakkaan clear photo-yo post link-o ayakkamo? 😊',
    ),
    "visual_size_or_budget": (
        'I found visually similar designs, but none matched all the size/budget details you mentioned. Would you like to see the closest designs instead? 😊',
        'ചിത്രവുമായി സാമ്യമുള്ള ഡിസൈനുകൾ കിട്ടി. നിങ്ങൾ പറഞ്ഞ സൈസും ബജറ്റും ഒരുമിച്ച് യോജിക്കുന്ന ഇനം കിട്ടിയില്ല. ഏറ്റവും സാമ്യമുള്ളവ കാണണോ? 😊',
        'Photo-yodu samyamulla designs kitti. Pakshe ningal paranja size-um budget-um orumichu match aayilla. Adutha designs kaanano? 😊',
    ),
    "closest_designs": (
        'These are the closest matching designs:',
        'ഏറ്റവും യോജിക്കുന്ന ഡിസൈനുകൾ:',
        'Ettavum cherunna designs:',
    ),
    "unmatched_name": (
        "I couldn't find a matching product in the catalogue. Could you share the product name or post link? 😊",
        'യോജിക്കുന്ന ഇനം കാറ്റലോഗിൽ കിട്ടിയില്ല. ഉൽപ്പന്നത്തിന്റെ പേരോ പോസ്റ്റിന്റെ ലിങ്കോ അയക്കാമോ? 😊',
        'Cherunna product catalogue-il kandilla. Product name allenkil post link ayakkamo? 😊',
    ),
    "other_designs": (
        'Here are some other designs:',
        'വേറെ ചില ഡിസൈനുകൾ:',
        'Vere chila designs:',
    ),
    "no_other_designs": (
        "I couldn't find another matching design in the catalogue.",
        'യോജിക്കുന്ന മറ്റൊരു ഡിസൈൻ കാറ്റലോഗിൽ കണ്ടെത്താനായില്ല.',
        'Cherunna vere design catalogue-il kandilla.',
    ),
    "unknown": (
        "I'm not fully sure about that. Please send the product name or post.",
        'ചോദ്യം കൃത്യമായി മനസ്സിലായില്ല. ഉൽപ്പന്നത്തിന്റെ പേരോ പോസ്റ്റോ അയക്കാമോ?',
        'Chodyam krithyamaayi manassilaayilla. Product name allenkil post ayakkamo?',
    ),
    "photo_sent": (
        "Sure 😊 Here's the photo of {name}.",
        'ഇതാ {name} എന്ന ഉൽപ്പന്നത്തിന്റെ ഫോട്ടോ 😊',
        'Ithaa {name}-inte photo 😊',
    ),
    "photo_sending": (
        "Sure 😊 I'll send you the photo of {name} now.",
        '{name} എന്ന ഉൽപ്പന്നത്തിന്റെ ഫോട്ടോ അയക്കാം 😊',
        '{name}-inte photo ayakkaam 😊',
    ),
    "size_heading": (
        'Available in size {size}:',
        '{size} സൈസിൽ ലഭ്യമായ ഇനങ്ങൾ:',
        '{size} size-il available aaya items:',
    ),
    "size_no_match": (
        'I couldn’t find an in-stock match in size {size}. Would you like me to check another size?',
        '{size} സൈസിൽ സ്റ്റോക്കുള്ള ഇനം കിട്ടിയില്ല. മറ്റൊരു സൈസ് നോക്കട്ടേ?',
        '{size} size-il stock ulla item kandilla. Vere size nokkatte?',
    ),
    "budget_alternatives": (
        "I couldn't find an exact match under {price}. These options are above that budget, so you can decide whether to consider them:",
        '{price}-ന് താഴെ യോജിക്കുന്ന ഇനം കിട്ടിയില്ല. ഇതിലും വില കൂടുതലുള്ള ചില ഇനങ്ങൾ:',
        '{price}-inu thaazhe cherunna item kandilla. Aa budget-inu mukalilulla chila options:',
    ),
    "visual_color_unknown": (
        "I couldn't confidently match the photo to a catalogue design, so I can't confirm whether this style comes in {color}. Could you share a clearer photo or the product/post link? 😊",
        'ചിത്രത്തിലെ ഡിസൈൻ തിരിച്ചറിയാനായില്ല. {color} നിറത്തിൽ കിട്ടുമോ എന്ന് നോക്കാൻ വ്യക്തമായ ഫോട്ടോയോ ലിങ്കോ അയക്കാമോ? 😊',
        'Photo-yile design thirichariyaan pattiyilla. {color} colour-il undo ennu nokkaan clear photo-yo link-o ayakkamo? 😊',
    ),
    "visual_color_missing": (
        "I couldn't find this same or a visually similar design in {color} right now. Would you like to see the closest available designs? 😊",
        '{color} നിറത്തിൽ ഇതുപോലുള്ള ഡിസൈൻ കിട്ടിയില്ല. ലഭ്യമായ സാമ്യമുള്ളവ കാണണോ? 😊',
        '{color} colour-il ithe pole oru design kandilla. Aduthulla available designs kaanano? 😊',
    ),
    "detail_known": (
        'Listed {detail} for {name}: {value}.',
        '{name} എന്ന ഉൽപ്പന്നത്തിന്റെ {detail}: {value}.',
        '{name}-inte {detail}: {value}.',
    ),
    "detail_missing": (
        'The catalogue doesn’t specify the {detail} for {name}. You can ask our team to confirm it.',
        '{name} എന്ന ഉൽപ്പന്നത്തിന്റെ {detail} കാറ്റലോഗിൽ നൽകിയിട്ടില്ല. കടയിലെ ടീമിനോട് ചോദിച്ച് ഉറപ്പാക്കാം.',
        '{name}-inte {detail} catalogue-il koduthittilla. Shop teaminodu chodichu urappaakkaam.',
    ),
    "lining_yes": (
        '{name} has lining.',
        '{name} എന്ന ഉൽപ്പന്നത്തിന് ലൈനിംഗ് ഉണ്ട്.',
        '{name}-inu lining undu.',
    ),
    "lining_no": (
        '{name} has no lining.',
        '{name} എന്ന ഉൽപ്പന്നത്തിന് ലൈനിംഗ് ഇല്ല.',
        '{name}-inu lining illa.',
    ),
    "product_price": (
        '{name} is {price}.',
        '{name} എന്ന ഉൽപ്പന്നത്തിന്റെ വില {price} ആണ്.',
        '{name}-inte vila {price} aanu.',
    ),
    "size_available": (
        'Yes 😊 {size} is available for {name}.',
        'അതെ 😊 {name} എന്ന ഉൽപ്പന്നം {size} സൈസിൽ കിട്ടും.',
        'Athe 😊 {name} {size} size-il kittum.',
    ),
    "size_unavailable": (
        'Sorry, {size} is not listed as available for {name}.',
        '{name} എന്ന ഉൽപ്പന്നം {size} സൈസിൽ സ്റ്റോക്കിൽ ഇല്ല.',
        '{name} {size} size-il stock illa.',
    ),
    "sizes_unknown": (
        "The catalogue doesn't list sizes for {name}.",
        '{name} എന്ന ഉൽപ്പന്നത്തിന്റെ സൈസുകൾ കാറ്റലോഗിൽ നൽകിയിട്ടില്ല.',
        '{name}-inte sizes catalogue-il koduthittilla.',
    ),
    "item_in_stock": (
        'Yes 😊 {name} is available for {price}.',
        'അതെ 😊 {name} {price} വിലയ്ക്ക് ലഭ്യമാണ്.',
        'Athe 😊 {name} {price}-inu stock-il undu.',
    ),
    "out_of_stock_label": (
        "out of stock",
        "സ്റ്റോക്കില്ല",
        "stock illa",
    ),
    "item_out_of_stock": (
        'Sorry, {name} is currently out of stock.',
        '{name} ഇപ്പോൾ സ്റ്റോക്കിൽ ഇല്ല.',
        '{name} ippol stock illa.',
    ),
    "visual_color_listed": (
        'Yes 😊 A visually similar design, {name}, is listed in {color}. {price}.',
        'അതെ 😊 സാമ്യമുള്ള {name} എന്ന ഡിസൈൻ {color} നിറത്തിൽ ലഭ്യമാണ്. വില {price}.',
        'Athe 😊 Samyamulla {name} design {color} colour-il undu. Vila {price}.',
    ),
    "visual_color_alternatives": (
        "I couldn't confirm {name} in {color}. Listed colours are: {colors}.",
        '{name} എന്ന ഉൽപ്പന്നം {color} നിറത്തിൽ ഉറപ്പാക്കാനായില്ല. നൽകിയ നിറങ്ങൾ: {colors}.',
        '{name} {color} colour-il undo ennu urappaakkaan pattiyilla. Listed colours: {colors}.',
    ),
    "colors_unknown": (
        "I don't have colour information listed for {name}.",
        '{name} എന്ന ഉൽപ്പന്നത്തിന്റെ നിറങ്ങൾ കാറ്റലോഗിൽ നൽകിയിട്ടില്ല.',
        '{name}-inte colours catalogue-il koduthittilla.',
    ),
    "available_colors": (
        'Available colours for {name}: {colors}.',
        '{name} എന്ന ഉൽപ്പന്നം ലഭ്യമായ നിറങ്ങൾ: {colors}.',
        '{name} kittunna colours: {colors}.',
    ),
    "product_link": (
        'Sure 😊 Here is the link for {name}: {link}',
        'ഇതാ {name} എന്ന ഉൽപ്പന്നത്തിന്റെ ലിങ്ക് 😊 {link}',
        'Ithaa {name}-inte link 😊 {link}',
    ),
    "link_missing": (
        "I don't have a product link listed for {name}.",
        '{name} എന്ന ഉൽപ്പന്നത്തിന്റെ ലിങ്ക് കാറ്റലോഗിൽ നൽകിയിട്ടില്ല.',
        '{name}-inte link catalogue-il koduthittilla.',
    ),
    "greeting": (
        'Hi 😊 How can I help you today?',
        'നമസ്കാരം 😊 എന്താണ് അന്വേഷിക്കുന്നത്?',
        'Namaskaram 😊 Enthu sahaayam venam?',
    ),
    "thanks": (
        "You're welcome 😊",
        'സന്തോഷം 😊 വേറെ എന്തെങ്കിലും അറിയണമെങ്കിൽ ചോദിക്കാം.',
        'Santhosham 😊 Vere enthenkilum ariyanenkil chodikkane.',
    ),
    "delivery_missing": (
        'Please message us for delivery details.',
        'ആ സ്ഥലത്തേക്ക് ഡെലിവറി ഉണ്ടോ എന്ന് ഇപ്പോൾ ഉറപ്പാക്കാൻ കഴിയുന്നില്ല.',
        'Aa sthalathekku delivery undo ennu ippol urappaakkaan pattunnilla.',
    ),
    "delivery_estimate": (
        'Our listed delivery estimate is {value}. 😊',
        'ഡെലിവറിക്ക് സാധാരണ എടുക്കുന്ന സമയം: {value}. 😊',
        'Delivery-kku saadharanam edukkunnathu {value} aanu 😊',
    ),
    "hours": (
        'Our working hours are {value}. 😊',
        'കടയുടെ പ്രവർത്തന സമയം: {value}. 😊',
        'Shopinte working hours {value} aanu 😊',
    ),
    "payment_unconfirmed": (
        "I don’t have confirmed payment options. You can ask the shop team to check, and I can still help with products, sizes or prices here.",
        "പണം അടയ്ക്കാനുള്ള മാർഗങ്ങൾ ഇപ്പോൾ സ്ഥിരീകരിച്ചിട്ടില്ല. അത് കടയിലെ ടീമിനോട് ചോദിക്കാം. ഉൽപ്പന്നം, സൈസ്, വില എന്നിവ ഇവിടെ നോക്കിത്തരാം.",
        "Payment options ippol confirm cheythittilla. Athu shop teaminodu chodikkaam. Product, size, vila enniva ivide nokki tharaam.",
    ),
    "payment_options": (
        'Our listed payment options are: {value}',
        'പണം അടയ്ക്കാനുള്ള മാർഗങ്ങൾ: {value}',
        'Payment cheyyaanulla options: {value}',
    ),
    "catalogue_heading": (
        'Here are some products from our catalogue 😊',
        'ഞങ്ങളുടെ കടയിലെ ചില ഉൽപ്പന്നങ്ങൾ 😊',
        'Njangalude shopile chila products 😊',
    ),
    "no_stock": (
        'I couldn’t find any in-stock matches in the catalogue. Would you like to try another style?',
        'നിങ്ങൾ ചോദിച്ച ഇനം സ്റ്റോക്കിൽ കണ്ടെത്താനായില്ല. വേറൊരു നിറമോ മോഡലോ നോക്കട്ടേ?',
        'Ningal chodicha item stock-il kandilla. Vere colour-o model-o nokkatte?',
    ),
    "offer_photo": (
        'Would you like to see a photo?',
        'ഫോട്ടോ കാണണോ?',
        'Photo kaanano?',
    ),
    "sizes_label": (
        'Available sizes: {value}',
        'ലഭ്യമായ സൈസുകൾ: {value}',
        'Kittunna sizes: {value}',
    ),
    "colors_label": (
        'colours: {value}',
        'നിറങ്ങൾ: {value}',
        'colours: {value}',
    ),
    "closest_photo_item": (
        'This looks closest to {name} ({price}). Is this the design you mean? 😊',
        'ചിത്രവുമായി ഏറ്റവും സാമ്യമുള്ളത് {name} ({price}) ആണ്. ഈ ഡിസൈനാണോ ഉദ്ദേശിച്ചത്? 😊',
        'Photo-yodu ettavum samyamullathu {name} ({price}) aanu. Ee design aano uddeshichathu? 😊',
    ),
    "fabric": (
        'fabric',
        'തുണി',
        'fabric',
    ),
    "lining": (
        'lining',
        'ലൈനിംഗ്',
        'lining',
    ),
    "saved_info": (
        '{value}',
        'കട നൽകിയ വിവരങ്ങൾ: {value}',
        'Shop kodutha vivarangal: {value}',
    ),
    "shop_location": (
        '{value}',
        'കടയുടെ സ്ഥലം: {value}',
        'Shopinte sthalam: {value}',
    ),
    "delivery_info": (
        '{value}',
        'ഡെലിവറി വിവരങ്ങൾ: {value}',
        'Delivery vivarangal: {value}',
    ),
    "shop_policy": (
        '{value}',
        'കടയുടെ നയം: {value}',
        'Shopinte policy: {value}',
    ),
}


def reply_text(language: str, key: str, **values) -> str:
    return _TEXT[key][_LANGUAGE_INDEX[language]].format(**values)
