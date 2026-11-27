-- Synthetic om.lua in the format Object Manager 1.13 generates. Invented names and ids only:
-- real project files carry credentials and household data and must never be committed here.
-- FwType 00000003

--STORAGE
STO99999 = OBJECT:new(44, "STO99999")

CLU100001 = OBJECT:new(0, 0xC0A80A0A, "CLU100001")
-- NAME_CLU CLU=CLU100001

CLU200002 = OBJECT:new(1, 0xC0A80A0B, "CLU200002")

THE1001 = OBJECT:new(18, "THE1001")
-- NAME_PERIPHERY Ground_Living_Thermostat=THE1001
PRE1002 = OBJECT:new(40, "PRE1002")
-- NAME_PERIPHERY Ground_Hall_Presence=PRE1002
TIM1003 = OBJECT:new(6, "TIM1003")
-- NAME_PERIPHERY Ground_Living_Blind_Timer_Clicks=TIM1003

-- IO_MODULES
 DOU2001 = OBJECT:new(4, mm_330000001, 0, "DOU2001")
-- NAME_IO Ground_Kitchen_Light_Island=DOU2001
 DOU2002 = OBJECT:new(4, mm_330000001, 1, "DOU2002")
-- NAME_IO x330000001_DOUT_02=DOU2002
 DIN2003 = OBJECT:new(3, mm_330000001, 0, "DIN2003")
-- NAME_IO Ground_Living_Switch_Blind_L=DIN2003
 LED2004 = OBJECT:new(49, mm_281000001, 0, "LED2004")
-- NAME_IO Ground_Stairs_Light_Led=LED2004
 LED2005 = OBJECT:new(72, mm_281000001, 0, "LED2005")
-- NAME_IO x281000001_LED_CCT_01=LED2005
 ROL2006 = OBJECT:new(24, mm_451000001, 0, "ROL2006")
-- NAME_IO Ground_Living_Blind_Slide=ROL2006

SAT3001 = GATE:new(101, "SAT3001")
-- NAME_PERIPHERY Ground_Kitchen_Pir=SAT3001
MOD3002 = GATE:new(200, "MOD3002")
-- NAME_PERIPHERY House_Ventilation_SupplyTemp=MOD3002

-- setVar type support
_type["Outside_Tank_Level"] = "number"
_type["Ground_Living_Blind_Mode"] = "string"
_type["clicks"] = "number"
