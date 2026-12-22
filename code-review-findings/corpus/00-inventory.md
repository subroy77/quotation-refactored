# corpus/00 — Inventory

Deterministic profile of every object in `_local_workspace_data` (reference folder, read-only). Tools: libmagic mime sniff, sha256sum, pdfinfo/pdftotext/pdffonts, openpyxl, Pillow. No AI. Kind is a deterministic heuristic (path + name + format), not a model.

Real buyer data: objects are referenced by relative path + SHA-256 only; no contents copied.

## Totals by kind

|kind|count|
|---|---|
|enquiry_document|188|
|description_doc|114|
|catalogue_ordering_info|105|
|spreadsheet|99|
|specification|34|
|image|23|
|noise_or_artifact|15|
|tag_list_index|11|
|prior_offer|9|
|datasheet|8|
|certificate|2|
|purchase_order|2|
|drawing|2|
|**TOTAL**|**612**|

## Totals by format (extension)

|ext|count|
|---|---|
|pdf|343|
|docx|128|
|xlsx|102|
|jpeg|14|
|xls|6|
|png|5|
|jpg|4|
|doc|4|
|ds_store|3|
|csv|2|
|db|1|

## Every object

|path|sha256[:16]|bytes|mime|pages/sheets|kind|flags|
|---|---|---|---|---|---|---|
|.DS_Store|c1c964b951bccbca|6148|application/octet-stream||noise_or_artifact||
|01_catalogs_and_manuals/.DS_Store|dbcdc8a21cc77456|6148|application/octet-stream||noise_or_artifact||
|01_catalogs_and_manuals/Catalogue/ADS.pdf|e19959c3719daea3|478053|application/pdf|p3|catalogue_ordering_info|tagged_pdf|
|01_catalogs_and_manuals/Catalogue/ALLPRONIX AL40 - AL100.pdf|acbba20556601cf9|500748|application/pdf|p2|catalogue_ordering_info|acroform;fonts_no_unicode;partial_or_sparse_text|
|01_catalogs_and_manuals/Catalogue/ATMI-Liquid.pdf|60d99b524351f50b|743676|application/pdf|p2|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/ATMI-Solid.pdf|4d0aeda997877edb|688175|application/pdf|p2|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/AWLR.pdf|d3c929c23fc9d3f8|606530|application/pdf|p4|catalogue_ordering_info||
|01_catalogs_and_manuals/Catalogue/BTFG.pdf|610f61bfca0e09c4|637255|application/pdf|p4|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/Booklet IIot.pdf|d6704500570c8152|5053298|application/pdf|p16|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/CCS.pdf|b2971e6ad04d82c2|259753|application/pdf|p1|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/CDS.pdf|0faef27e6670ec75|1448726|application/pdf|p2|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/CFPS.pdf|1cb0d8ac0747126f|593303|application/pdf|p2|catalogue_ordering_info|tagged_pdf|
|01_catalogs_and_manuals/Catalogue/CFS.pdf|6502eff5e639b7d4|1085965|application/pdf|p5|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/CFT.pdf|4404f11c02df2373|635119|application/pdf|p2|catalogue_ordering_info|acroform;tagged_pdf|
|01_catalogs_and_manuals/Catalogue/CNS.pdf|6e04b18b1e79a9a6|1126863|application/pdf|p7|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/CPLS.pdf|166a2c98b37140ba|375245|application/pdf|p3|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/CPS.pdf|eb7264c6e9fa9936|1651210|application/pdf|p2|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/CPT.pdf|02489700e47284a3|1090503|application/pdf|p2|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/Consolidated catalog 2024.pdf|42c3649134361021|5552163|application/pdf|p20|catalogue_ordering_info|no_text_layer_scan|
|01_catalogs_and_manuals/Catalogue/DRFA.pdf|403c1fe6369beb46|559895|application/pdf|p3|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/DS.pdf|db970da4fa974540|2505356|application/pdf|p8|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/DTL.pdf|4936bdb23dd0f96f|255988|application/pdf|p2|catalogue_ordering_info||
|01_catalogs_and_manuals/Catalogue/DTT.pdf|e5c00e4ef49610e1|1136121|application/pdf|p3|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/ECR.pdf|9874a15f8f17f0c2|236078|application/pdf|p1|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/ECS.pdf|5e31d7d2466faf6b|815440|application/pdf|p5|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/ECT.pdf|aa0d39196789cbd7|321029|application/pdf|p2|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/FBG.pdf|13dd262b7deffe1c|2213441|application/pdf|p8|catalogue_ordering_info|fonts_no_unicode;no_text_layer_scan|
|01_catalogs_and_manuals/Catalogue/FDG.pdf|3d172b52d4030ca3|712503|application/pdf|p5|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/FGSO_FGSI.pdf|a594292be55589b2|3054550|application/pdf|p10|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/FGT.pdf|2bce7cd0e851dce0|735005|application/pdf|p6|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/FPS.pdf|af1a157e1b9bafa9|1013913|application/pdf|p6|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/FPSB.pdf|76a8e820e7706840|671268|application/pdf|p2|catalogue_ordering_info|acroform;tagged_pdf|
|01_catalogs_and_manuals/Catalogue/FPSO.pdf|0ff83c1d98e32f0f|172172|application/pdf|p1|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/FTG.pdf|2d768ec17a08c654|1004010|application/pdf|p8|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/FTS Minituba.pdf|06ef7d5512c6d71c|277689|application/pdf|p3|catalogue_ordering_info||
|01_catalogs_and_manuals/Catalogue/FTS Obconical, Biconical.pdf|1dc2b7189b3b63f9|1186642|application/pdf|p4|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/FTS-R.pdf|7321e99068fa3a9f|530832|application/pdf|p1|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/G-TROL.pdf|c07dd7a6f50016d1|294709|application/pdf|p2|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/HLT-Aqua.pdf|395ba89b4fc8531d|199326|application/pdf|p2|catalogue_ordering_info||
|01_catalogs_and_manuals/Catalogue/HLT.pdf|5180965625e71411|1197555|application/pdf|p3|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/INTROL 81.pdf|c840b04d5c4aa059|883873|application/pdf|p4|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/INTROL 91.pdf|28a2f924db059397|370990|application/pdf|p2|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/INTROL-140.pdf|8355dd8811a47e0e|1339359|application/pdf|p1|catalogue_ordering_info|acroform|
|01_catalogs_and_manuals/Catalogue/INTROL-AQUA.pdf|410e16c66baeec04|283756|application/pdf|p2|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/LLT.pdf|c7d6f30f397eedaf|519539|application/pdf|p3|catalogue_ordering_info||
|01_catalogs_and_manuals/Catalogue/LPCATOR.pdf|57605c4f38dfdac6|905798|application/pdf|p2|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/MDG.pdf|fe7518daf5b4883f|449041|application/pdf|p1|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/MFDG.pdf|0bdae3c7addefa77|563364|application/pdf|p2|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/MFGS.pdf|923263be6fc001d5|467299|application/pdf|p3|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/MFPS.pdf|7e1d3bbe06957412|758411|application/pdf|p3|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/MLG Detail Broucher.pdf|2977246bf6d0de42|3063363|application/pdf|p32|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/MLG Supplimentry Devices.pdf|e233e2e4e1053ac1|555503|application/pdf|p7|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/MLG.pdf|f17d936efc023171|5195531|application/pdf|p13|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/MLGB.pdf|3fb63be905ab6ff4|497206|application/pdf|p2|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/MLT.pdf|543baa590d8f7238|213965|application/pdf|p2|catalogue_ordering_info||
|01_catalogs_and_manuals/Catalogue/MTTG.pdf|27b20f62c37a383b|626589|application/pdf|p2|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/MVFSL.pdf|c66bcd8c7d765290|186019|application/pdf|p2|catalogue_ordering_info||
|01_catalogs_and_manuals/Catalogue/OLG.pdf|86164d5a02de9880|325145|application/pdf|p1|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/PT-Aqua.pdf|cc5750647a25b8e8|257852|application/pdf|p2|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/PT.pdf|72e14de936154878|298487|application/pdf|p2|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/PTL.pdf|8233483857f9c3ce|605672|application/pdf|p2|catalogue_ordering_info|acroform;no_text_layer_scan|
|01_catalogs_and_manuals/Catalogue/RFA.pdf|20c9572c1764c650|2001402|application/pdf|p2|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/RFC.pdf|813e9f1a367f9c81|274087|application/pdf|p2|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/RFG-TFG.pdf|5e0d4694f2bcf2ef|2799819|application/pdf|p7|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/RFGB.pdf|cc8b27df20700974|717868|application/pdf|p5|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/RFS.pdf|9ddc0acdb08b8018|185864|application/pdf|p2|catalogue_ordering_info||
|01_catalogs_and_manuals/Catalogue/RPLS.pdf|59dbf5215895b8d0|1626450|application/pdf|p2|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/RTD.pdf|b46798c51a026fbe|730177|application/pdf|p11|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/Short Form.pdf|5683627d9c345e05|2131453|application/pdf|p4|catalogue_ordering_info|no_text_layer_scan|
|01_catalogs_and_manuals/Catalogue/Short Form_GMI.pdf|69883e656b068826|1826823|application/pdf|p2|catalogue_ordering_info|no_text_layer_scan|
|01_catalogs_and_manuals/Catalogue/Short Form_Overseas.pdf|79e738c66c5091a3|1029763|application/pdf|p2|catalogue_ordering_info|no_text_layer_scan|
|01_catalogs_and_manuals/Catalogue/TAC.pdf|4c9bffc489d50b3e|400183|application/pdf|p3|catalogue_ordering_info||
|01_catalogs_and_manuals/Catalogue/TAPS.pdf|e77f3100bec34135|168798|application/pdf|p2|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/TBCD.pdf|559015deea095856|426607|application/pdf|p3|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/TBDS.pdf|0d8bdd8335081599|340583|application/pdf|p3|catalogue_ordering_info||
|01_catalogs_and_manuals/Catalogue/TBLG.pdf|a7ee1d4bb122aa37|1089914|application/pdf|p6|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/TBS.pdf|8e7bdec785651d79|674228|application/pdf|p2|catalogue_ordering_info|fonts_no_unicode;tagged_pdf|
|01_catalogs_and_manuals/Catalogue/TCCT.pdf|dcd037634a1170a1|305308|application/pdf|p1|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/TCGS.pdf|fc4c524baae56197|255789|application/pdf|p2|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/TCP.pdf|f4a871dea4b5a16a|1479804|application/pdf|p7|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/TDAS.pdf|62e7d4976531df3c|920160|application/pdf|p3|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/TFGB.pdf|899e6e0b0adfcad9|1143249|application/pdf|p5|catalogue_ordering_info|no_text_layer_scan|
|01_catalogs_and_manuals/Catalogue/TLC.pdf|423f27d965a6fb69|574732|application/pdf|p3|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/TLIC.pdf|8ed770fada8ed95d|677619|application/pdf|p4|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/TLICP.pdf|1da7a0d64b64aa39|366136|application/pdf|p2|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/TOCF.pdf|3ecc250c6083bc6a|1353717|application/pdf|p5|catalogue_ordering_info|no_text_layer_scan|
|01_catalogs_and_manuals/Catalogue/TSC.pdf|137651f79cc2957f|310128|application/pdf|p3|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/TSG.pdf|7627f08e6348cd59|164471|application/pdf|p2|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/TSI.pdf|1201520b4b0b1b36|246507|application/pdf|p1|catalogue_ordering_info||
|01_catalogs_and_manuals/Catalogue/TTG.pdf|52a9d8284073f1f6|707938|application/pdf|p6|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/TTGB.pdf|bc96cf608e781fef|369967|application/pdf|p4|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/TTWB.pdf|3da8180ade6f8922|615728|application/pdf|p1|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/TUIC.pdf|cb4549b2361e174a|704962|application/pdf|p3|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/Thermocouple Sensors.pdf|3a2a768a7735ba92|967039|application/pdf|p18|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/Therwowell.pdf|37ba171cfb444d59|346645|application/pdf|p10|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/ULTRATROL.pdf|261977f29b1bfe32|548952|application/pdf|p4|catalogue_ordering_info||
|01_catalogs_and_manuals/Catalogue/ULTRAXR.pdf|6c90457a4e934fb2|419227|application/pdf|p1|catalogue_ordering_info||
|01_catalogs_and_manuals/Catalogue/UltraXI.pdf|b315fa914f55e1fe|358359|application/pdf|p1|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/Ultranxt.pdf|06f2e9488ad1013e|963944|application/pdf|p3|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/Ultratrol-Y.pdf|0b8eb43c4f4785f3|1165157|application/pdf|p4|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/Ultratrol-YO.pdf|6b9430750a3aad89|258785|application/pdf|p1|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/Unitrol.pdf|fd24a633bedb1e36|303076|application/pdf|p3|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/VFSL.pdf|ac0e3a77d53dadd9|866522|application/pdf|p5|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/VFSS.pdf|50e6f0609b405f01|526279|application/pdf|p5|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/VLC.pdf|1b447e3ada48be3d|1288804|application/pdf|p4|catalogue_ordering_info|acroform;fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/VRS.pdf|6167ab253d9ea537|144371|application/pdf|p1|catalogue_ordering_info|fonts_no_unicode|
|01_catalogs_and_manuals/Catalogue/WFG.pdf|64356ec2ccf6b620|508044|application/pdf|p4|catalogue_ordering_info|fonts_no_unicode|
|02_enquiries_raw/.DS_Store|c776c14278504b16|6148|application/octet-stream||noise_or_artifact||
|02_enquiries_raw/7101-7200/07110 DRG.pdf|b098071f175be54f|420225|application/pdf|p6|enquiry_document|fonts_no_unicode;page_rotated|
|02_enquiries_raw/7101-7200/07111 DRG.pdf|9119ffcfda42cd9f|150476|application/pdf|p1|enquiry_document|page_rotated|
|02_enquiries_raw/7101-7200/07129 DRG.pdf|8cd1ef79428441a2|114289|application/pdf|p2|enquiry_document|fonts_no_unicode;page_rotated|
|02_enquiries_raw/7101-7200/07129R1 DRG.pdf|aabe5237f99c90c2|112017|application/pdf|p2|enquiry_document|fonts_no_unicode;page_rotated|
|02_enquiries_raw/7101-7200/07165 DRG.pdf|be344490243275b9|146375|application/pdf|p2|enquiry_document|fonts_no_unicode;page_rotated|
|02_enquiries_raw/7101-7200/07173 DRG.pdf|4c5100e0d4eaff58|262615|application/pdf|p4|enquiry_document|fonts_no_unicode;page_rotated|
|02_enquiries_raw/7101-7200/07185 DRG.pdf|1163595abaa347c5|53984|application/pdf|p1|enquiry_document|fonts_no_unicode;page_rotated|
|02_enquiries_raw/7101-7200/7101-Price.xlsx|216fbf831a9260c5|9260|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7101-enq.pdf|b31dba8e5d6ac0d7|304444|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7101.docx|ec72c12a4585f565|170780|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7102-enq.pdf|7b0691db261d5ca3|232733|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7103-36-FY23-24-C01-D05-R3.pdf|941b15f865646c86|1197506|application/pdf|p5|enquiry_document||
|02_enquiries_raw/7101-7200/7103-DRG 2502602.000-001 R1.pdf|ffb1a1223129f899|201048|application/pdf|p2|enquiry_document|no_text_layer_scan;page_rotated|
|02_enquiries_raw/7101-7200/7103-ENQ1.pdf|22c8a6e43e085749|615659|application/pdf|p4|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7103-PRICE.xlsx|e3258a2841adba54|12289|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7103-enq.pdf|fbc3ebc20d032cb3|799993|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7103.docx|e4f1ef43168a09a9|168638|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7104-PRICE.xlsx|e356823f2d755da2|8998|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7104-enq.pdf|f50b17e47657f9c0|844949|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7104.docx|0dc812ce2635538b|165841|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7104R1-PRICE.xlsx|d4a507c8ae3390b8|8999|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7104R1.docx|90784410507d5ba7|166067|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7105-PRICE.xlsx|d350a05fbc971a50|10718|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7105-enq.pdf|f8be4def2d7441bf|158078|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7105.docx|9f0914aff932e02b|167252|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7106-PRICE.xlsx|3d533d277eed781d|8632|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7106-enq.pdf|8358e889cc9037ce|580794|application/pdf|p3|enquiry_document||
|02_enquiries_raw/7101-7200/7106.docx|ea6dae577ae4b915|166579|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7107-WN-NF,UF CIP JACKETED TANK 300 LIT.pdf|64f057f840080624|282214|application/pdf|p1|enquiry_document|page_rotated|
|02_enquiries_raw/7101-7200/7107-enq.pdf|44145788555e1d86|730095|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7108-DPS-082026-PO-0164 Pune Techtrol Pvt Ltd (Magnetic Tubular Level Gauge S....pdf|70d5086bcbf08ca3|70908|application/pdf|p5|purchase_order||
|02_enquiries_raw/7101-7200/7108-DPS-2425-PO-0260 Pune Techtrol Pvt Ltd ( Magnetic Level Gauges ).pdf|e5c0120c0792ecb0|72691|application/pdf|p6|purchase_order||
|02_enquiries_raw/7101-7200/7108-enq.pdf|377e2c70f969b7ad|184960|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7109-BNVNL - 17.08.26/7109-GeM-Bidding-9688357.pdf|7e4262ef22372edd|97344|application/pdf|p6|specification||
|02_enquiries_raw/7101-7200/7109-BNVNL - 17.08.26/7109-new-GTC-on-1774431996 (1).pdf|6e1e97a8f9baf8f5|741220|application/pdf|p57|specification||
|02_enquiries_raw/7101-7200/7109-BNVNL - 17.08.26/7109-tender_requirement_2026-07-31-10-39-43_f73f69662b60c5656100cc5d4a054293.pdf|c6c84f9077af2215|521662|application/pdf|p1|specification||
|02_enquiries_raw/7101-7200/7109-ENQ.pdf|f8c6f7e76663db15|214507|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7109-GeM-Bidding-9688357.pdf|7e4262ef22372edd|97344|application/pdf|p6|specification||
|02_enquiries_raw/7101-7200/7109-new-GTC-on-1774431996 (1).pdf|6e1e97a8f9baf8f5|741220|application/pdf|p57|specification||
|02_enquiries_raw/7101-7200/7109-tender_requirement_2026-07-31-10-39-43_f73f69662b60c5656100cc5d4a054293.pdf|c6c84f9077af2215|521662|application/pdf|p1|specification||
|02_enquiries_raw/7101-7200/7110 CQ Reply - 08.10.26.pdf|7148f29f4f55c28c|639143|application/pdf|p5|enquiry_document|acroform;fonts_no_unicode|
|02_enquiries_raw/7101-7200/7110 CQ reply/7110 CQ Reply - 08.10.26.pdf|7148f29f4f55c28c|639143|application/pdf|p5|enquiry_document|acroform;fonts_no_unicode|
|02_enquiries_raw/7101-7200/7110 CQ reply/Annex - M_MIL - ULTRANXT.pdf|4975631ab8985fec|175974|application/pdf|p1|specification|fonts_no_unicode|
|02_enquiries_raw/7101-7200/7110 CQ reply/HAWK Authorised Distributor 31_03_2027.pdf|115782dde86d2c47|180511|application/pdf|p1|enquiry_document|fonts_no_unicode;tagged_pdf|
|02_enquiries_raw/7101-7200/7110 TECHNICAL.docx|3adf0bb5779787f4|196743|application/vnd.openxmlformats-officedocument.wordprocessingml.document||specification|embedded_images|
|02_enquiries_raw/7101-7200/7110 online/7110_01_Undertaking.pdf|d363dcabac57c67d|397363|application/pdf|p1|enquiry_document|fonts_no_unicode|
|02_enquiries_raw/7101-7200/7110 online/7110_02_Annex-M_ MII.pdf|beafde3d802c40bd|2330216|application/pdf|p12|specification|fonts_no_unicode|
|02_enquiries_raw/7101-7200/7110 online/7110_02_Annex-M_.pdf|beafde3d802c40bd|2330216|application/pdf|p12|specification|fonts_no_unicode|
|02_enquiries_raw/7101-7200/7110 online/7110_03_.pdf|8f437193fcb733d8|119797|application/pdf|p5|enquiry_document|fonts_no_unicode|
|02_enquiries_raw/7101-7200/7110 online/7110_04_Annex-F.pdf|a81053afff7d30d5|417862|application/pdf|p4|specification|fonts_no_unicode|
|02_enquiries_raw/7101-7200/7110 online/7110_EMD_EXEMPTION_.pdf|e897094dda0c33f1|2349964|application/pdf|p12|enquiry_document|fonts_no_unicode|
|02_enquiries_raw/7101-7200/7110 online/7110_TECHNICAL_OFFER FINAL.pdf|0861d830797242c7|2128996|application/pdf|p52|prior_offer|fonts_no_unicode|
|02_enquiries_raw/7101-7200/7110 online/CERTIFICATE.pdf|1c8a4de5d9def01f|938759|application/pdf|p9|certificate|fonts_no_unicode;no_text_layer_scan|
|02_enquiries_raw/7101-7200/7110 online/ONLINE SUBMIT PRICE.xlsx|87d25e6ca042d00c|12347|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7110-ENQ.pdf|7ef546ec8bfd86e2|121685|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7110-GeM-Bidding-9566059.pdf|13b73e2f35b7b694|227156|application/pdf|p25|specification||
|02_enquiries_raw/7101-7200/7110-NPCIL - 18.08.26/7110-GeM-Bidding-9566059.pdf|13b73e2f35b7b694|227156|application/pdf|p25|specification||
|02_enquiries_raw/7101-7200/7110-NPCIL - 18.08.26/7110-SPECS1.pdf|3a711d9e7f0dc50e|158603|application/pdf|p25|specification||
|02_enquiries_raw/7101-7200/7110-NPCIL - 18.08.26/7110-SPECS2.pdf|3dc73c5a9d6fae89|2596585|application/pdf|p9|specification|acroform;fonts_no_unicode|
|02_enquiries_raw/7101-7200/7110-NPCIL - 18.08.26/7110-final_format_pune_techtrol_-1_2026-07-03-16-41-34_e47dd0b088db41000ba9c2e768029df0.csv|301d652bb9c83ea8|1927|text/csv||spreadsheet|csv|
|02_enquiries_raw/7101-7200/7110-NPCIL - 18.08.26/7110-new-GTC-on-1774431996.pdf|6e1e97a8f9baf8f5|741220|application/pdf|p57|specification||
|02_enquiries_raw/7101-7200/7110-PRICE.xlsx|d521038745be9851|13397|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7110-SPECS1.pdf|3a711d9e7f0dc50e|158603|application/pdf|p25|specification||
|02_enquiries_raw/7101-7200/7110-SPECS2.pdf|a9d7454f57b9ffa4|1199441|application/pdf|p9|specification||
|02_enquiries_raw/7101-7200/7110-final_format_pune_techtrol_-1_2026-07-03-16-41-34_e47dd0b088db41000ba9c2e768029df0.csv|9c3ca35c90c2a705|3388|text/csv||spreadsheet|csv|
|02_enquiries_raw/7101-7200/7110-new-GTC-on-1774431996.pdf|6e1e97a8f9baf8f5|741220|application/pdf|p57|specification||
|02_enquiries_raw/7101-7200/7110.docx|42c0e3bc78c07c91|197749|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7111-4103.pdf|f30f9e761619e0b7|76738|application/pdf|p2|enquiry_document|fonts_no_unicode|
|02_enquiries_raw/7101-7200/7111-ENQ.pdf|b17d587d781c7e7c|1349163|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7111-EUREKA EMAIL.pdf|b39ac444d36faf76|839478|application/pdf|p3|enquiry_document||
|02_enquiries_raw/7101-7200/7111-EUREKA OFFER 4103.pdf|f30f9e761619e0b7|76738|application/pdf|p2|prior_offer|fonts_no_unicode|
|02_enquiries_raw/7101-7200/7111-IMG1.jpeg|493a9a8a1cfd284e|102504|image/jpeg|576x1280|image||
|02_enquiries_raw/7101-7200/7111-IMG2.jpeg|ba3c534b1e276822|92504|image/jpeg|576x1280|image||
|02_enquiries_raw/7101-7200/7111-PRICE.xlsx|ae9447bef33def4d|8484|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7111-RJW EMAIL.pdf|ce50d4dd14881d9c|1402606|application/pdf|p3|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7111-enq1.pdf|37b1b50eb76547d4|847962|application/pdf|p3|enquiry_document||
|02_enquiries_raw/7101-7200/7111.docx|73dc04da75ee8456|164923|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7112-2604-003-MEF023- Callibration Pot- Rev A.xlsx|63d69989bd99a4b9|108988|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|tag_list_index|ext_links|
|02_enquiries_raw/7101-7200/7112-ENQ.pdf|4dd5d42c988873ff|141660|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7113 INTERNAL EMAIL.pdf|ff9cfe2beb505adf|441146|application/pdf|p4|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7113 PRICE.xlsx|e26564fa217c9f1f|9416|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7113-CORR.pdf|24bb2a9eaf76fd9c|381373|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7113-ENQ.pdf|af2ed6d4d9152570|225315|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7113.docx|785a9952a046604e|170840|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7114-ENQ-1.pdf|5537b6738c138da4|327251|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7114-ENQ.pdf|0615c8d76cb9337d|171655|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7114-IMG1.jpeg|fdd657064057c0cf|81099|image/jpeg|1200x1599|image||
|02_enquiries_raw/7101-7200/7114-IMG2.jpeg|f348388706c3b19b|76839|image/jpeg|1200x1599|image||
|02_enquiries_raw/7101-7200/7114-IMG3.jpeg|8a0d0a72733e1d71|147171|image/jpeg|1200x1599|image||
|02_enquiries_raw/7101-7200/7115 -PRICE.xlsx|688e6e3ba571a937|9778|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7115 internal email.pdf|4dc607b9744d3e17|331986|application/pdf|p2|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7115-ENQ.pdf|e166ba1ca00eadb2|641123|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7115-SCHEDULE519136.pdf|b0b5a2e3fba3a7ff|974828|application/pdf|p3|enquiry_document||
|02_enquiries_raw/7101-7200/7115.docx|6050f1c89e8f96e8|166448|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7116-ENQ.pdf|30481cef4f83e632|231403|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7116-PRICE.xlsx|b33cda878b454e61|12428|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s2|spreadsheet|multi_sheet|
|02_enquiries_raw/7101-7200/7116.docx|965a2efb528d5a71|171544|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7117-0269 TECHNICAL OFFER submitted in ariba.pdf|b7c2750b1adcb0da|2636199|application/pdf|p24|prior_offer|acroform;fonts_no_unicode|
|02_enquiries_raw/7101-7200/7117-ENQ.pdf|434d8df46cd3b524|772220|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7117-Line item 2100498681.pdf|6dbf7f3c6500d8fc|189518|application/pdf|p1|enquiry_document|no_text_layer_scan;page_rotated|
|02_enquiries_raw/7101-7200/7117-Line item 2100837912.png|a1bfdb53dd3e1b8f|177547|image/png|804x487|image|low_dpi_image|
|02_enquiries_raw/7101-7200/7117-PRICE.xlsx|b17e43fb4f32c0ac|10066|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7117-TENDER 1600640631- 3100891030- Revenue Supply-VIJAYNAGAR SPRNKR, GAGE,LVL,MGNTC BICOLR FLPPR_0-1100 MM.pdf|8022f84cc2776f15|243117|application/pdf|p7|specification|fonts_no_unicode;tagged_pdf|
|02_enquiries_raw/7101-7200/7117-TENDER 1600640631- 3100891030- Revenue Supply-VIJAYNAGAR SPRNKR, GAGE,LVL,MGNTC BICOLR FLPPR_0-1100 MM.xls|41ac7d47a6eae192|140288|application/vnd.ms-excel||spreadsheet|legacy_ole2|
|02_enquiries_raw/7101-7200/7118- PRICE.xlsx|11951765c4d2a1fd|9306|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7118-ENQ.pdf|f22e6db42af4bae8|1705477|application/pdf|p10|enquiry_document||
|02_enquiries_raw/7101-7200/7118.docx|a10619dccb4d5677|165708|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7119 CORR REPLY.pdf|b321e98708232206|355568|application/pdf|p3|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7119 CORR.pdf|80f02a7192d45167|339133|application/pdf|p3|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7119-ENQ.pdf|0f58aa32a03734eb|141643|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7119-IMG.jpg|31976eba88003f5e|158187|image/jpeg|800x572|image|low_dpi_image|
|02_enquiries_raw/7101-7200/7120- PRICE.xlsx|dd87e5d8d817b037|9231|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7120-ENQ.pdf|4bf4199e3c543a72|204620|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7120.docx|2191fbaeea5c3613|166216|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7121 TECHNICAL OFFER.pdf|7ba1e018dfbd1fef|1369209|application/pdf|p6|prior_offer|fonts_no_unicode|
|02_enquiries_raw/7101-7200/7121 TECHNICAL.docx|6dc291096bf4a68e|187680|application/vnd.openxmlformats-officedocument.wordprocessingml.document||specification|embedded_images|
|02_enquiries_raw/7101-7200/7121-DSCOMP.pdf|27a025e20e54c83b|1193698|application/pdf|p1|enquiry_document|acroform;fonts_no_unicode|
|02_enquiries_raw/7101-7200/7121-ENQ.pdf|37ea5f26859fbe53|216929|application/pdf|p3|enquiry_document||
|02_enquiries_raw/7101-7200/7121-RFX-40108_project_details_vendor_report_2026-08-11_07-03-13-387.pdf|7b039846edcf6968|32374|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7121-price.xlsx|86d84cae323f022f|8571|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7121-procol_event_rfx_commercial-RFX-40108.xlsx|87f8b37a01be0164|21164|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s11|spreadsheet|hidden_sheets;multi_sheet|
|02_enquiries_raw/7101-7200/7121-procol_event_rfx_technical-RFX-40108.xlsx|ed9c82f29b48e93d|8362|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s4|spreadsheet|hidden_sheets;multi_sheet|
|02_enquiries_raw/7101-7200/7121.docx|e9d51ce0616311c9|187437|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7122-ENQ.pdf|e85df93cb992e1b4|474455|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7122-PRICE.xlsx|1099287d8178679b|10260|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s3|spreadsheet|multi_sheet|
|02_enquiries_raw/7101-7200/7122.docx|f9b984fa0b30b44e|168048|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7123-CORR.pdf|50de6349323ccad8|353185|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7123-ENQ.pdf|bd16cc1caa6a81c3|156030|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7123-PRICE.xlsx|87aabe2d33e33641|10184|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7123.docx|031c5c3125d76b63|165859|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7124-ENQ.pdf|eba5e53659b12471|195266|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7124-Price.xlsx|4bee09b0172e0e58|9404|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7124.docx|72569276f9f57bc5|174525|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7125 PRICE.xlsx|3d56b2185b1330ea|9378|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7125-6. PJ-2796 IPDS of LS.XLSX|03c5a0af4198c21c|9802|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7125-ENQ.pdf|c155e12f34856876|330166|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7125.docx|9c1db5333257f8d9|171069|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7126 PRICE.xlsx|58b8a82382eae797|9334|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7126-ENQ.pdf|b072154e3fa5acde|448003|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7126.docx|dec00f5bd6e56a71|169146|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7127-ENQ.pdf|b6891ea96ad5c7de|194050|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7127-I2OP43476_U1_625060004R-.pdf|0ca2fd1e0882c6dc|33910|application/pdf|p7|enquiry_document|fonts_no_unicode|
|02_enquiries_raw/7101-7200/7127-price.xlsx|8c5ac1c44dec8ad5|8037|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7127.docx|d524950178e3584a|170070|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7128 HYC OFFER R2444_SureSense+ FRC1_355 Q_Ver.pdf|147b2e0ff4025c36|245896|application/pdf|p2|prior_offer|fonts_no_unicode;tagged_pdf|
|02_enquiries_raw/7101-7200/7128 PRICE.xlsx|a3de68bc1a645005|9205|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7128 TQ REPLY.pdf|004c40a131865c7a|4959745|application/pdf|p18|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7128-ENQ.pdf|f17081d59db9d636|7461026|application/pdf|p15|enquiry_document||
|02_enquiries_raw/7101-7200/7128.docx|68e27f60839f1fe1|166796|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7129-ENQ.pdf|11d02de02bdb103a|438300|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7129-PRICE.xlsx|fa80f3146cce01e0|9880|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7129.docx|f09de62c7c79aa88|170131|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7129R1-ENQ.pdf|650316a9e65ba2b7|268158|application/pdf|p3|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7129R1.docx|9a0457c884d773ec|170069|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7129R2.docx|2fbf495746d518c2|170218|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7130-ENQ.pdf|24e96b0527322979|218710|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7130-PRICE.xlsx|1fc756ec0595c0b8|12531|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7130.docx|f04212103ebdf67c|165879|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7131-ENQ.pdf|3360c0681bd72b89|123722|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7131-PRICE.xlsx|8cd9e899a9b41267|12422|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7131.docx|14982258dc4f949e|165689|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7132-CORR.pdf|0bb2c0c6ebcc6e73|319229|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7132-ENQ 1.pdf|affab52faeb7ebc1|372419|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7132-ENQ.pdf|2622ca596dfcf525|175647|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7132-Float Level Switch.pdf|98da0b3919235ec8|844053|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7132-GST CERTIFICATE.pdf|f296a60f31cc8bd8|138855|application/pdf|p3|certificate|acroform;fonts_no_unicode|
|02_enquiries_raw/7101-7200/7132-PRICE.xlsx|b38940a9114fe406|10327|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7132.docx|249ec88bac3b97f2|167969|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7132R1-ENQ.pdf|47d0ce9e6f4f75f5|467569|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7132R1.docx|44381c0e5f2af537|168107|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7133-AGES-GL-13-002 REV.1-SEP. 2021-POSITIVE MATERIAL IDENTIFICATION OF EQUIPMENT AND PIPING.PDF|5ad1f871441adcbc|1494671|application/pdf|p18|enquiry_document|acroform;fonts_no_unicode;tagged_pdf|
|02_enquiries_raw/7101-7200/7133-AGES-SP-13-002 REV.1-NOV. 2021-PROCUREMENT INSPECTION & CERTIFICATION REQUIREMENT IN PROJECTS.PDF|b448a13bda3952d1|6910734|application/pdf|p285|specification|acroform;fonts_no_unicode;tagged_pdf|
|02_enquiries_raw/7101-7200/7133-AGPS-SP-I&C-007 Process Measurement Instrumentation.pdf|44deb874c344eb1d|1130305|application/pdf|p81|enquiry_document|acroform;fonts_no_unicode;tagged_pdf|
|02_enquiries_raw/7101-7200/7133-AGPS-SP-I&C-016 Instrument Installation Design and Piping Classes.pdf|4f74289562099f06|921740|application/pdf|p61|enquiry_document|acroform;tagged_pdf|
|02_enquiries_raw/7101-7200/7133-ENQ.pdf|976fa8745b7b9bc5|277734|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7134-PRICE.xlsx|30ae25bf164aaff0|12447|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7134-enq.pdf|4cf6535b079f49e6|118330|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7134.docx|b300e041d9440bc5|166020|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7135-PRICE.xlsx|36f5fbd7f5696381|10643|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7135-enq.pdf|4a97160b28050d01|148663|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7135.docx|dbb7e948886e2806|170072|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7136-PRICE.xlsx|93d28891732c9534|9793|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7136-enq.pdf|7ca212ab58f28bab|207531|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7136.docx|2353958fb7bebda2|169581|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7136R1-ENQ.pdf|db7d7110c2404bf3|438932|application/pdf|p5|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7136R1.docx|9f4c13288d0a2599|171008|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7136R2-ENQ.pdf|4d4a7cfa736e476a|377162|application/pdf|p6|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7136R2.docx|497c0ddf8e67a5db|177195|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7136R3.docx|8069f0eb2f350b72|177321|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7137-ADDRESS.pdf|b91165f9daa5f732|1289160|application/pdf|p3|enquiry_document||
|02_enquiries_raw/7101-7200/7137-ENQ.pdf|a6944049bfd0d414|280345|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7137-PRICE.xlsx|0a82926ff0403273|9967|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7137.docx|8ae23039b4166c57|166246|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7138-ENQ.pdf|b7ecfa920a623738|3232460|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7138-PRICE.xlsx|8262c59663e17687|9128|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7138.docx|ffa3d6273851492d|166384|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7139-ENQ.pdf|3d0e871f279ec516|216895|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7139-PRICE.xlsx|ef2059d26f858f5c|8710|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7139.docx|52781f3167b96c73|164806|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7139R1-ENQ.pdf|8c78ada154788022|306478|application/pdf|p3|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7139R1.docx|1fb5f40fadb82091|165029|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7140-ENQ SPEC LEVEL GAUGE WITH CONTACT.XLS|3adaf75f2f20162e|45056|application/vnd.ms-excel||spreadsheet|legacy_ole2|
|02_enquiries_raw/7101-7200/7140-ENQ SPEC LEVEL SWITCH.xls|097b4684a57be22b|52224|application/vnd.ms-excel||spreadsheet|legacy_ole2|
|02_enquiries_raw/7101-7200/7140-ENQ.pdf|d5b6728be0d4496b|185759|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7140-Price.xlsx|6c1be415a2fab4c0|9574|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7140.docx|0edb8a2a27fc6f0f|175373|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7141-PRICE.xlsx|795114c02ac8c206|9113|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7141-enq.pdf|adb165826d588b51|431423|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7141.docx|d1cf1523437b531d|167674|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7142 TECHNICAL OFFER.pdf|642577281850fe34|2031682|application/pdf|p15|prior_offer|acroform;fonts_no_unicode|
|02_enquiries_raw/7101-7200/7142 TECHNICAL.docx|319ead0437509e50|188351|application/vnd.openxmlformats-officedocument.wordprocessingml.document||specification|embedded_images|
|02_enquiries_raw/7101-7200/7142-ENQ.pdf|0af0e9fa3ed8f5e4|322905|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7142-RFX-34012_project_details_vendor_report_2026-07-08_07-09-49-897.pdf|a17ff2c740cb93e0|32195|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7142-price.xlsx|b84c03f4cc30fcde|9751|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7142-procol_event_rfx-34012_08-07-26_07-09.xlsx|1bb1fe6663958309|17896|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s9|spreadsheet|hidden_sheets;multi_sheet|
|02_enquiries_raw/7101-7200/7142.docx|9f8176875e6ae5da|188567|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7143-PRICE.xlsx|1ed3c5e48978f53b|10148|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7143-enq.pdf|4e64503d69ef1061|177231|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7143-img.jpg|978d00fb21e30574|99994|image/jpeg|960x1280|image||
|02_enquiries_raw/7101-7200/7143.docx|f181231df0d210da|165648|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7144-PRICE.xlsx|b95a2d369e0c5546|8972|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7144-enq.pdf|78fc1186fc3f26e8|215218|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7144.docx|ce8bd6358f6dba13|166137|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7144R1-COMMENTS.pdf|a63360050d6d4266|1500328|application/pdf|p2|enquiry_document|acroform;fonts_no_unicode;tagged_pdf|
|02_enquiries_raw/7101-7200/7144R1-ENQ.pdf|d57849281bf1a967|401327|application/pdf|p3|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7144R1.docx|99ce4b831d2bd8cd|166900|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7145-PRICE.xlsx|126e759cbfd4724b|9313|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7145-enq.pdf|60d15b075616b5e4|659796|application/pdf|p3|enquiry_document||
|02_enquiries_raw/7101-7200/7145.docx|bc6d7cabf7a1c599|167586|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7146-CONFIRM REQ FOR LEVEL SWITCH J 60640 CFBC GHUGUS PR 170008199 RFQ 3000016826.pdf|8a22e9de9363d196|117187|application/pdf|p2|enquiry_document|fonts_no_unicode;tagged_pdf|
|02_enquiries_raw/7101-7200/7146-CONFIRM REQ FOR LEVEL SWITCH J 60640 CFBC GHUGUS PR 170008199 RFQ 3000016826.xls|568b3f9d4b1b670c|52736|application/vnd.ms-excel||spreadsheet|legacy_ole2|
|02_enquiries_raw/7101-7200/7146-ENQ.pdf|35e48ed0e16f8c43|237973|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7146-PRICE.xlsx|c3b33f764398d066|9957|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7146.docx|d022253263b4c0df|180246|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7147 CATLOGUE ULTRATROL-H.pdf|7530b64fd49365f2|403886|application/pdf|p3|enquiry_document||
|02_enquiries_raw/7101-7200/7147-AAJ EMAIL.pdf|c305628b32d23aae|221514|application/pdf|p2|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7147-ENQ.pdf|551f05a334207a10|192102|application/pdf|p1|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7147-PRICE.xlsx|54a7f7696e3e5ed5|62001|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet|embedded_images|
|02_enquiries_raw/7101-7200/7147.docx|2d97808b037324c0|170789|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7148-ENQ.pdf|89d35893d0d7340a|419869|application/pdf|p3|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7148-Price.xlsx|b82595bae988b7b7|9219|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7148.docx|ece7d5480f3460c9|172233|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7149-ENQ.pdf|bcb2cfc3d18760aa|316496|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7149-PRICE.xlsx|d4fe38576fe8afdd|10147|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7149.docx|cdf5b2f07189a0cb|166222|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7150-ENQ 1.pdf|3781c60729e5fa92|385264|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7150-ENQ.pdf|17db94b2ce9a048f|118694|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7150-krishna mail.pdf|b6a4ed0d9156a0bb|527981|application/pdf|p2|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7150-price.xlsx|6360c29514676cea|8963|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7150.docx|4fa65c389ca4f0b2|167898|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7151-Deviation List.xlsx|f07d3f379d160e0a|31755|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|tag_list_index|embedded_images|
|02_enquiries_raw/7101-7200/7151-ENQ.pdf|3a85e2b8153ac1cb|283101|application/pdf|p3|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7151-J26004.01-80-279_R00.pdf|c8e9cd174fca704f|283021|application/pdf|p5|enquiry_document|fonts_no_unicode;tagged_pdf|
|02_enquiries_raw/7101-7200/7151-J26004.01-81-279_R00.pdf|a1295271925e13dc|448025|application/pdf|p10|enquiry_document|fonts_no_unicode;tagged_pdf|
|02_enquiries_raw/7101-7200/7151-PRICE.xlsx|83668968b9c0bfd2|9024|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7151-SB-RC-00001_R02.xlsx|bf3e16de7c177240|26709|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet|embedded_images|
|02_enquiries_raw/7101-7200/7151.docx|26a2911c1c21efb2|167105|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7152-ANNEXURE-1.pdf|21512f261f76443e|236033|application/pdf|p6|specification|no_text_layer_scan|
|02_enquiries_raw/7101-7200/7152-ENQ.pdf|b147d3828e44bdee|574041|application/pdf|p4|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7152-ENQ1.pdf|27238700a246d391|528695|application/pdf|p4|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7152-PRICE.xlsx|c10561149e4079a7|8797|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7152.docx|65fdbc76faeb015b|167226|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7153 CORR.pdf|fa1c0d599f890f85|381420|application/pdf|p3|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7153 CP.pdf|ebdb13ce9231d8f2|693373|application/pdf|p3|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7153 PRICE.xlsx|6534b96a1920026e|9297|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7153-ENQ.pdf|d56169a01c388639|121182|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7153.docx|dcacad57e2d667ee|171009|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7154-ENQ.pdf|670485d29a326baa|248692|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7154-PRICE.xlsx|28697ddf5133cbea|9995|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s3|spreadsheet|multi_sheet|
|02_enquiries_raw/7101-7200/7154.docx|c483678a2d3dc968|166464|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7155-ENQ.pdf|d3fe3749444596e3|463006|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7155-PRICE.xlsx|ac51e79220a3c8e4|9022|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7155.docx|c76290e056b6fad0|170947|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7156-ENQ.pdf|7e1dbcbf988f9cc9|95119|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7156-PRICE.xlsx|32a0bcf736749eae|12438|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7156.docx|76bd5976c0fb0513|166031|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7157-ENQ.pdf|6d8910fdbe78e8eb|165819|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7157-PRICE.xlsx|5b376da115424c7d|8677|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7157-eureka offer.doc|feed67cd06629432|412160|application/msword||prior_offer|legacy_ole2|
|02_enquiries_raw/7101-7200/7157.docx|33e03d4654f62641|168059|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7158-ENQ.pdf|485844fabbe6011a|316461|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7158-PRICE.xlsx|8d9e60cbaf32af08|12225|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7158.docx|a301b0ba743b3b74|164354|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7159-ENQ.pdf|c47ece1b30dd490c|237505|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7159-PRICE.xlsx|2a57acb6324f4975|9818|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7159.docx|9c6f1ba4ec9404fb|167121|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7160-ENQ.pdf|690a1f9e6b0d09d8|222197|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7161 CORR 2.pdf|a2c01d99f3f399d4|974765|application/pdf|p4|enquiry_document|tagged_pdf;type3_fonts|
|02_enquiries_raw/7101-7200/7161 CORR REPLY.pdf|fc3959284efefe20|1181657|application/pdf|p5|enquiry_document|tagged_pdf;type3_fonts|
|02_enquiries_raw/7101-7200/7161 CORR.pdf|2f9550078f2dac1c|521690|application/pdf|p2|enquiry_document|tagged_pdf;type3_fonts|
|02_enquiries_raw/7101-7200/7161 PRICE.xlsx|b2f9e616f682185e|9289|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7161-ENQ.pdf|595657401308fce4|523451|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7161.docx|494472d5e49314cf|169789|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7162-ENQ.pdf|0423c3c821baf368|406315|application/pdf|p3|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7162-PRICE.xlsx|0fdac1365403c4a8|8883|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7162.docx|00c4f77e12977d3b|166363|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7163-ENQ.pdf|dc7fbe50dfbf3c78|234672|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7163-PRICE.xlsx|b40f72aa87d4cdc4|15984|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7163.docx|622f5fe59c445bba|165091|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7164-ENQ.pdf|53a0fe85c6ba0873|643016|application/pdf|p3|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7164-PRICE.xlsx|4f4b7da181fdd280|9460|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7164.docx|52962ea6e4ca5fc2|169990|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7165-Datasheet -LC - 1916 Rev 0.pdf|b6344ac68182000c|175931|application/pdf|p3|datasheet|fonts_no_unicode;tagged_pdf|
|02_enquiries_raw/7101-7200/7165-Datasheet -LG - 1916 Rev 0.pdf|412207b81fe81540|186941|application/pdf|p3|datasheet|fonts_no_unicode;tagged_pdf|
|02_enquiries_raw/7101-7200/7165-ENQ.pdf|27c78498bf0f7cc3|306772|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7165-LI 26-27 ENQ 0086-TECHTROL.pdf|f471051960d8e19c|489357|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7165-PRICE.xlsx|4dd5a09b3e643c80|9880|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7165.docx|8b491425d2200572|175687|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7166-ENQ.pdf|ebfc18d475b76ac0|270355|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7167-ENQ.pdf|3488ac103c0f59fb|193489|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7167-price.xlsx|1e5559c91d911490|8810|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7167.docx|f8dc9e24bed91ec1|167877|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7168-ENQ.pdf|3aed6ca039a0527f|172383|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7168-N-26022-IN-10-ITS-0016-LS-Float type-R1.xlsx|bb598276f61e5350|208144|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s3|spreadsheet|multi_sheet|
|02_enquiries_raw/7101-7200/7168-PRICE.xlsx|d2674c6d8c5b50c6|10985|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7168.docx|38a6b665483d8962|170842|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7169-ENQ.pdf|0c43ab9d83511ff6|206135|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7169-PRICE.xlsx|6906b8a74c3a9810|9133|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7169-SE-IFBD-2501-PDE-IDS-LG-001-R0.xlsx|fedeed175ce4d014|89495|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s2|spreadsheet|embedded_images;multi_sheet|
|02_enquiries_raw/7101-7200/7169.docx|414b985d5f06f2e6|168837|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7170 CORR.pdf|6456c8452d4a22ff|357801|application/pdf|p3|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7170-ENQ.pdf|36ef98eab56aca57|333902|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7170-level switch datasheet (1).pdf|09b93b403abb0afc|633701|application/pdf|p2|datasheet|fonts_no_unicode;no_text_layer_scan;tagged_pdf|
|02_enquiries_raw/7101-7200/7171-ADDRESS.pdf|b4dc0d26decd7a02|481833|application/pdf|p4|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7171-CORR.pdf|73ca036a3262f77d|314991|application/pdf|p4|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7171-ENQ.pdf|424b5a04a230198e|311171|application/pdf|p3|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7172-ENQ.pdf|ebbc5a46d97fd7b6|359425|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7172-PRICE.xlsx|6d4437b11226cb21|10638|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s2|spreadsheet|multi_sheet|
|02_enquiries_raw/7101-7200/7172.docx|a808d712d8bd5ffd|164272|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7173-0-62506-E42291A-04RA.pdf|07d773a23ceab6ec|42241|application/pdf|p8|enquiry_document|acroform;fonts_no_unicode|
|02_enquiries_raw/7101-7200/7173-ENQ.pdf|f417c5d7460195e1|328456|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7173-TECH SM CONF.pdf|c65da454e80aaeca|525818|application/pdf|p6|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7173.docx|b9388dfde859eb8e|181684|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7174-ENQ.pdf|92e97ee920dc4139|130444|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7174-PRICE.xlsx|1d799432a30dab7d|9296|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7174.docx|8d5e9dd05b8568d2|170605|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7175-ENQ.pdf|4bedd81f38247168|395560|application/pdf|p3|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7175-FONL259009 - GAD (1) (1).pdf|5e9e75c3d37981c1|422641|application/pdf|p1|drawing|fonts_no_unicode;tagged_pdf|
|02_enquiries_raw/7101-7200/7175-PRICE.xlsx|4ebb1f9850ade921|9974|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7175.docx|853aa68e695ca6cc|167153|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7176-DRG.pdf|90c88af35a8daed6|203528|application/pdf|p1|enquiry_document|no_text_layer_scan;page_rotated|
|02_enquiries_raw/7101-7200/7176-ENQ.pdf|c6c955d8f909e067|176501|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7176-PRICE.xlsx|cbf6e13e1e3293c5|9224|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7176.docx|b66e21d8fef6cf61|171365|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7177-ENQ.pdf|a6cb235232c471f7|235503|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7177-PRICE.xlsx|f9f0655c4e1ff758|9075|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7177.docx|e0441b10d3988229|167641|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7178-ENQ.pdf|6fcf1952582f841d|331196|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7178-SIM-17-101983-MP-3309-00005-0000-01 (1).pdf|347d469f78748599|1698954|application/pdf|p17|enquiry_document|acroform;fonts_no_unicode;tagged_pdf|
|02_enquiries_raw/7101-7200/7179 Final Section 2 Ann-2 final signed stamp 16_09_2026 (Paymnet Term).pdf|8784ae04756a0e0a|55795|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7179 Final Section 2 Ann-2 final signed stamp 16_09_2026.pdf|6c2e66c7143898e1|68793|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7179 Final Section 2 Ann-2 final signed stamp.pdf|4f8164c68e55a1b7|908323|application/pdf|p2|enquiry_document|no_text_layer_scan|
|02_enquiries_raw/7101-7200/7179 GTC  CORRECTION AND UPDATE.docx|e8e3d53c2209a0de|14780|application/vnd.openxmlformats-officedocument.wordprocessingml.document||specification||
|02_enquiries_raw/7101-7200/7179 REV Terms & Condition Signed sgg.pdf|3b17bc9311862715|8809653|application/pdf|p24|specification|fonts_no_unicode;page_rotated|
|02_enquiries_raw/7101-7200/7179-2.1_GTC Deviations FINAL.xlsx|49b3c699c9773152|35014|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|tag_list_index|embedded_images|
|02_enquiries_raw/7101-7200/7179-2.1_GTC Deviations Format.xlsx|1919c85315d4a969|25111|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|tag_list_index|embedded_images|
|02_enquiries_raw/7101-7200/7179-2.1_REV GTC Deviations clauses.xlsx|70c2064cc909761f|36386|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|tag_list_index|embedded_images|
|02_enquiries_raw/7101-7200/7179-5985R3.docx|534d4dddad671656|178905|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7179-Comm. Terms.pdf|7b04f2c355f9bf3a|2392929|application/pdf|p15|specification|acroform;fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7179-Final Deviation Sheet.xlsx|36fd5976f57fa3d2|36623|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|tag_list_index|embedded_images|
|02_enquiries_raw/7101-7200/7179-Integrity Pact - Template (General) - Pre Contract.pdf|7f4f7b8f02ce40d9|181254|application/pdf|p9|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7179-PRICE.xlsx|f3d396dc9f31561c|10656|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7179-Price Schedule Tag Wise.xlsx|dc144c6750adfe09|45778|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s3|tag_list_index|embedded_images;multi_sheet|
|02_enquiries_raw/7101-7200/7179-Section-2 GTC High Value.pdf|fc5503ac0a0dbf38|1265205|application/pdf|p51|specification|acroform;fonts_no_unicode;tagged_pdf|
|02_enquiries_raw/7101-7200/7179-Section-2 GTC signed c.pdf|f6d9568facd27549|525212|application/pdf|p51|specification|fonts_no_unicode|
|02_enquiries_raw/7101-7200/7179.docx|fdc7d5475533c0b7|176363|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7179R1-ENQ.pdf|0aeaa893e8f53b6c|1193769|application/pdf|p18|enquiry_document|tagged_pdf;type3_fonts|
|02_enquiries_raw/7101-7200/7179R1-Price Schedule Tag Wise.xlsx|974813861ae0aaca|46863|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s3|tag_list_index|embedded_images;multi_sheet|
|02_enquiries_raw/7101-7200/7179R1.docx|e85606c43354ce27|176286|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7179R2-ENQ.pdf|ef069f27d3697143|2837878|application/pdf|p16|enquiry_document||
|02_enquiries_raw/7101-7200/7179R2-Price Schedule Tag Wise.xlsx|fa9e0358abb7161d|46908|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s3|tag_list_index|embedded_images;multi_sheet|
|02_enquiries_raw/7101-7200/7179R2-Pune Techtrol - final tech offer.pdf|a6b0cc22f5b7a7f0|571002|application/pdf|p3|prior_offer|acroform;fonts_no_unicode|
|02_enquiries_raw/7101-7200/7179R2.docx|02583b365c2c68a3|177061|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7179R3.docx|ce1289c9f7257314|177146|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7179R4.docx|02bde2515bd1b553|177830|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7179R5-ENQ.pdf|54e8692fb01f6068|3610079|application/pdf|p20|enquiry_document||
|02_enquiries_raw/7101-7200/7179R5-Final Deviation Sheet 31_08_2026.xlsx|dbbaf1a47762c75f|37540|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|tag_list_index|embedded_images|
|02_enquiries_raw/7101-7200/7179R5-Final Signed & Stamped GTC-sgg.pdf|7014be1d9c9fd00a|497295|application/pdf|p45|specification|acroform;fonts_no_unicode|
|02_enquiries_raw/7101-7200/7179R5-GTC Signed & Stamped 31_08_2026.pdf|9e3c534b203e97aa|465371|application/pdf|p23|specification||
|02_enquiries_raw/7101-7200/7179R5-Packing Charges.pdf|2c6949c56d953737|1363291|application/pdf|p3|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7179R5-Price Schedule Tag Wise - Float & Dial.xlsx|f4cf1d51dc1843f6|37970|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s2|tag_list_index|embedded_images;multi_sheet|
|02_enquiries_raw/7101-7200/7179R5.docx|c267ce5c41836acf|172889|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7180-1000917980.jpg|9f74e927caeb1aa2|237594|image/jpeg|1536x2040|image|low_dpi_image|
|02_enquiries_raw/7101-7200/7180-Agent Conf.pdf|89f53b9b05b40844|334397|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7180-ENQ.pdf|1ebec96052191c0f|311333|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7180-IMG-20260812-WA0005.jpg|087a397e68d04130|123791|image/jpeg|1204x1600|image||
|02_enquiries_raw/7101-7200/7180-PRICE.xlsx|58374d6763d897b8|8509|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7180.docx|5294ae31dadb704e|166360|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7181-ENQ.pdf|aaaf1dd1ae7a1c61|153882|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7181-ENQ_PUNE Tech_LG-62 PO-DIN00.xls|f5346d4a595331b4|116224|application/vnd.ms-excel||spreadsheet|legacy_ole2|
|02_enquiries_raw/7101-7200/7181-PRICE.xlsx|23032c17cfa90ea0|9084|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7181.docx|1c9e0265c17477db|165504|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7182-ENQ.pdf|09b493eb81479c0b|550169|application/pdf|p3|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7182-PRICE.xlsx|fac9b7128e5f2261|9528|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7182.docx|902d5a3dcab0ff06|169880|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7183-ENQ.pdf|a895f478987c33b6|354215|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7183-PRICE.xlsx|85a3a21a701dc7cd|12506|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7183.docx|e5bdf9e44829f082|165672|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7184-ENQ.pdf|57645979ebb6d104|342194|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7184-Eureka offer.docx|cd33a88872336ad8|68157|application/vnd.openxmlformats-officedocument.wordprocessingml.document||prior_offer|embedded_images|
|02_enquiries_raw/7101-7200/7184-PRICE.xlsx|9c7f29fe49e8ae43|8465|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7184.docx|577db55fa8a7fdc9|165413|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7185 INTERNAL EMAIL - RADAR.pdf|34b086926fd35c05|355877|application/pdf|p2|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7185-ADDRESS.pdf|0a432081799bc88b|248627|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7185-ENQ.pdf|39a3821c819d317f|175556|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7185-QA-51 DPT Specifications.png|03bd065b80d54629|250348|image/png|932x792|image|low_dpi_image|
|02_enquiries_raw/7101-7200/7185-QA-51 LI Datasheet.pdf|f000148059f18663|321195|application/pdf|p3|datasheet|no_text_layer_scan|
|02_enquiries_raw/7101-7200/7185-QA-51 LT Datasheet.pdf|117f8b300a211fa5|361535|application/pdf|p3|datasheet|no_text_layer_scan|
|02_enquiries_raw/7101-7200/7185-QA-51 PI Datasheet.pdf|529fe6b110d9fc3b|1401028|application/pdf|p11|datasheet|no_text_layer_scan|
|02_enquiries_raw/7101-7200/7185-QA-51 PS Specifications.png|230ff244d9fa8eb2|215893|image/png|1292x597|image|low_dpi_image|
|02_enquiries_raw/7101-7200/7185-QA-51 PT Datasheet.pdf|bb591839314f07d1|684766|application/pdf|p5|datasheet|no_text_layer_scan|
|02_enquiries_raw/7101-7200/7185-QA-51 TT Datasheet.pdf|2a4761b1afc3a06b|679499|application/pdf|p4|datasheet|no_text_layer_scan|
|02_enquiries_raw/7101-7200/7185-aaj conf.pdf|4975db58c485fb92|350382|application/pdf|p4|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7185-cp.png|70021293ddf783e3|509161|image/png|2880x1024|image||
|02_enquiries_raw/7101-7200/7185-price.png|70021293ddf783e3|509161|image/png|2880x1024|image||
|02_enquiries_raw/7101-7200/7185-price.xlsx|079d5ecba54471ee|8670|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7185.docx|9015912dcb11802e|168353|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7186-ENQ.pdf|f121e0e1aeb56ecd|202320|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7186-PRICE.xlsx|28edffe0b571d1c1|8885|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7186.docx|0bed8d95a9f1c6a2|165887|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7187-ENQ.pdf|b98de9fceaf13719|100736|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7187-POKJ2627_45_PuneTechtrolPvt.Ltd.pdf|d3e08ede39c01388|252013|application/pdf|p3|enquiry_document|fonts_no_unicode;tagged_pdf|
|02_enquiries_raw/7101-7200/7187-PRICE.xlsx|6b4f5c90e2f85744|9952|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7187.docx|729860181d314e49|167031|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7188-ADD.pdf|dd688221488a5166|317540|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7188-ENQ.pdf|6b35edd646498285|260587|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7188-PRICE.xlsx|25ff9677d2d82e7c|10151|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7188-WhatsApp Image 2026-07-29 at 12.25.59 PM.jpeg|b0573d2141235c46|96343|image/jpeg|1048x1280|image||
|02_enquiries_raw/7101-7200/7188.docx|cba287f2086a4376|165494|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7189-Corr.pdf|a6e9774639f357d2|577828|application/pdf|p3|enquiry_document||
|02_enquiries_raw/7101-7200/7189-ENQ.pdf|a61eb69b6b358441|216299|application/pdf|p2|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7189-Rfq 1100255405.docx|9a417d00ece44c71|16594|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc||
|02_enquiries_raw/7101-7200/7189.docx|5107fbe639af7440|171304|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7190-ENQ.pdf|5e67e92d88e67af6|170731|application/pdf|p1|enquiry_document|fonts_no_unicode;type3_fonts|
|02_enquiries_raw/7101-7200/7190-LEVCON_COLOURPORT_TYPE_LEVEL_GAUGE_.xls|24c8011c84cf5a5e|30720|application/vnd.ms-excel||spreadsheet|legacy_ole2|
|02_enquiries_raw/7101-7200/7190-WhatsApp Image 2026-08-10 at 5.58.24 PM (1).jpeg|0c508df730810bb2|239666|image/jpeg|719x1600|image||
|02_enquiries_raw/7101-7200/7190-WhatsApp Image 2026-08-10 at 5.58.24 PM.jpeg|e2d615c6473ebfab|201327|image/jpeg|719x1600|image||
|02_enquiries_raw/7101-7200/7190-WhatsApp Image 2026-08-10 at 6.00.06 PM (1).jpeg|129a3887fbaacdbf|260635|image/jpeg|719x1600|image||
|02_enquiries_raw/7101-7200/7190-WhatsApp Image 2026-08-10 at 6.00.06 PM.jpeg|5c7a7af974922a1c|138479|image/jpeg|719x1600|image||
|02_enquiries_raw/7101-7200/7190-WhatsApp Image 2026-08-10 at 6.00.07 PM (1).jpeg|335fb5ac949ad3c4|230576|image/jpeg|719x1600|image||
|02_enquiries_raw/7101-7200/7190-WhatsApp Image 2026-08-10 at 6.00.07 PM.jpeg|a37203f0a07c8221|237560|image/jpeg|719x1600|image||
|02_enquiries_raw/7101-7200/7191-DRG.pdf|62de25f657d42bff|260546|application/pdf|p2|enquiry_document|no_text_layer_scan;page_rotated|
|02_enquiries_raw/7101-7200/7191-PRICE.xlsx|b197198bbdb669a0|9756|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7191-Specification.pdf|ffcc76519ce2b5dc|607708|application/pdf|p1|specification||
|02_enquiries_raw/7101-7200/7191-enq.pdf|1d0bf733531b692a|615409|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7191.docx|f55ab2e1bf653349|172159|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7191R1-ENQ.pdf|6543a240740e8aa9|436818|application/pdf|p3|enquiry_document|tagged_pdf|
|02_enquiries_raw/7101-7200/7191R1.docx|cf777db6f8783fac|172209|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7192- PRICE.xlsx|5f112d793cdaed6a|9235|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7192-Address.pdf|9de5fe8ba4399e6c|275588|application/pdf|p3|enquiry_document||
|02_enquiries_raw/7101-7200/7192-enq.pdf|42ecb4f4bbfbbc47|180641|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7192.docx|06afc4b9dd7c5a6f|165751|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7193-PRICE.xlsx|68583b5f3905ceaa|9763|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7193-SPQ.docx|8445155abf039632|15341|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc||
|02_enquiries_raw/7101-7200/7193-enq.pdf|a3818baf4f2ec4b2|1044284|application/pdf|p3|enquiry_document||
|02_enquiries_raw/7101-7200/7193.docx|fdc702f57b76670e|175303|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7194-SPECS.doc|e6951c98de36ade6|30681|text/html||specification|legacy_ole2;mime_ext_mismatch:text/html|
|02_enquiries_raw/7101-7200/7194-enq.pdf|082b024a494c4708|248805|application/pdf|p3|enquiry_document||
|02_enquiries_raw/7101-7200/7195-Address.jpeg|d7d01878f27fba68|96785|image/jpeg|1455x878|image||
|02_enquiries_raw/7101-7200/7195-DRG.jpeg|d7821373f0df00f1|82103|image/jpeg|959x1600|image||
|02_enquiries_raw/7101-7200/7195-PRICE.xlsx|bfa71c49f42418ab|9242|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7195.docx|c8421b6ae28704cb|168343|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7195R1.docx|cf875398673780a7|168643|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7196-Conflict.pdf|441de4eb2f87d058|11868|application/pdf|p1|enquiry_document|fonts_no_unicode;tagged_pdf|
|02_enquiries_raw/7101-7200/7196-Drawing.pdf|8342aee7ce5ceb10|84628|application/pdf|p1|drawing|fonts_no_unicode|
|02_enquiries_raw/7101-7200/7196-ENQ.pdf|0080800a909190bf|177586|application/pdf|p1|enquiry_document||
|02_enquiries_raw/7101-7200/7196-GeM-Bidding-9746997.pdf|ae6d6197d7a3f578|107058|application/pdf|p8|specification||
|02_enquiries_raw/7101-7200/7197-ENQ.pdf|245bd3fa13f92f71|867756|application/pdf|p7|enquiry_document||
|02_enquiries_raw/7101-7200/7197-PRICE.xlsx|646f3e5f13e477a7|9400|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7197.docx|f7dd0e67fa6d6463|171323|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7198-ENQ.pdf|691427e8377c2479|522816|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7198.docx|6918a931fd925186|169403|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7199-ENQ.pdf|252f83fd9bf5e3e5|665726|application/pdf|p3|enquiry_document||
|02_enquiries_raw/7101-7200/7199-l 000136 pune techtrol rev-01 18.04.2026.pdf|b9f9338eeb49443b|78993|application/pdf|p4|enquiry_document||
|02_enquiries_raw/7101-7200/7199-price.xlsx|8da928770703e01a|8763|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7199.docx|8b5bdf74e969d9e6|167250|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/7200-ENQ.pdf|001bc27fc4141e0b|812123|application/pdf|p2|enquiry_document||
|02_enquiries_raw/7101-7200/7200-PRICE.xlsx|555f65f8e0ff8642|9645|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/7200.docx|fd4adbd38ec4c7a1|166849|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc|embedded_images|
|02_enquiries_raw/7101-7200/AAKANKSHA.docx|49291df92116a60c|16614|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc||
|02_enquiries_raw/7101-7200/HI TECH.docx|8933bea12d926297|15090|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc||
|02_enquiries_raw/7101-7200/MANGALAM.docx|1ed383d44349b848|14458|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc||
|02_enquiries_raw/7101-7200/MARK.docx|514f815e02f5170c|15980|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc||
|02_enquiries_raw/7101-7200/MEZUR.docx|f8b89f61f4692948|13576|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc||
|02_enquiries_raw/7101-7200/RIDDHI.docx|e2feeafddcdc53ac|15067|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc||
|02_enquiries_raw/7101-7200/SAMARTH.docx|f8c91d6071c437d8|19345|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc||
|02_enquiries_raw/7101-7200/SIDDHI.docx|e4f242b08b1c405d|14867|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc||
|02_enquiries_raw/7101-7200/SRF.docx|92313a2c701a3556|16333|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc||
|02_enquiries_raw/7101-7200/Thumbs.db|8db77e17b1f0a53c|253440|application/CDFV2||noise_or_artifact||
|02_enquiries_raw/7101-7200/UNIKVERSAL.docx|05061201e504b073|14833|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc||
|02_enquiries_raw/7101-7200/VIMSON-PRICE.xlsx|db5ed29374920652|10547|application/vnd.openxmlformats-officedocument.spreadsheetml.sheet|s1|spreadsheet||
|02_enquiries_raw/7101-7200/VIMSON.docx|af1fcfeeef0a414b|20102|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc||
|02_enquiries_raw/7101-7200/hydropure.docx|f0eeb46a04ec6040|14851|application/vnd.openxmlformats-officedocument.wordprocessingml.document||description_doc||
|02_enquiries_raw/7101-7200/~$57-eureka offer.doc|4002a36a2a39d088|162|application/octet-stream||noise_or_artifact|legacy_ole2;mime_ext_mismatch:application/octet-stream|
|02_enquiries_raw/7101-7200/~$7136.docx|d12eaf24e1dd0b21|162|application/octet-stream||noise_or_artifact|mime_ext_mismatch:application/octet-stream|
|02_enquiries_raw/7101-7200/~$7139.docx|ba1a2642116458b0|162|application/octet-stream||noise_or_artifact|mime_ext_mismatch:application/octet-stream|
|02_enquiries_raw/7101-7200/~$7154.docx|302bd00c3e1f5323|162|application/octet-stream||noise_or_artifact|mime_ext_mismatch:application/octet-stream|
|02_enquiries_raw/7101-7200/~$7156.docx|d0036a5143c33f46|162|application/octet-stream||noise_or_artifact|mime_ext_mismatch:application/octet-stream|
|02_enquiries_raw/7101-7200/~$7174.docx|ffa393fd49ce2263|162|application/octet-stream||noise_or_artifact|mime_ext_mismatch:application/octet-stream|
|02_enquiries_raw/7101-7200/~$7177.docx|67c20a43f01615eb|162|application/octet-stream||noise_or_artifact|mime_ext_mismatch:application/octet-stream|
|02_enquiries_raw/7101-7200/~$7179.docx|053a397e7faa4f0e|162|application/octet-stream||noise_or_artifact|mime_ext_mismatch:application/octet-stream|
|02_enquiries_raw/7101-7200/~$7179R5.docx|e1986dadbf2a3b30|162|application/octet-stream||noise_or_artifact|mime_ext_mismatch:application/octet-stream|
|02_enquiries_raw/7101-7200/~$79 GTC  CORRECTION AND UPDATE.docx|5c83727481982e40|162|application/octet-stream||noise_or_artifact|mime_ext_mismatch:application/octet-stream|
|02_enquiries_raw/7101-7200/~$94-SPECS.doc|52641e25bc231c4b|162|application/octet-stream||noise_or_artifact|legacy_ole2;mime_ext_mismatch:application/octet-stream|
