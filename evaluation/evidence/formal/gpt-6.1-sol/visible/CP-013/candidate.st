FUNCTION_BLOCK FB_Office_HVAC_Multi_mode_Energy_Saving_Control
VAR_INPUT
    OCCUPANCY_DETECTED : BOOL;
    ENERGY_SAVING_MODE : BOOL;
    HVAC_MODE_SELECTOR : INT;
END_VAR
VAR_OUTPUT
    SUPPLY_FAN_RUN : BOOL := FALSE;
    TEMP_SETPOINT_ADJUST : INT := 0;
END_VAR
VAR
    localQualificationCount : INT := 0;
    localOccupancy : BOOL;
    localEnergySaving : BOOL;
    localMode : INT;
END_VAR
localOccupancy := OCCUPANCY_DETECTED;
localEnergySaving := ENERGY_SAVING_MODE;
localMode := HVAC_MODE_SELECTOR;

IF localOccupancy AND (localMode <> 3) THEN
    IF localQualificationCount < 3000 THEN
        localQualificationCount := localQualificationCount + 1;
    END_IF;
ELSE
    localQualificationCount := 0;
END_IF;

SUPPLY_FAN_RUN := (localQualificationCount = 3000);

IF localMode = 3 THEN
    TEMP_SETPOINT_ADJUST := 4;
ELSIF localOccupancy THEN
    TEMP_SETPOINT_ADJUST := 0;
ELSE
    CASE localMode OF
        0:
            IF localEnergySaving THEN
                TEMP_SETPOINT_ADJUST := 3;
            ELSE
                TEMP_SETPOINT_ADJUST := 2;
            END_IF;
        1:
            TEMP_SETPOINT_ADJUST := 1;
    ELSE
        TEMP_SETPOINT_ADJUST := 4;
    END_CASE;
END_IF;
END_FUNCTION_BLOCK
