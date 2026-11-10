FUNCTION_BLOCK FB_aeration_blower_delayed_start
VAR_INPUT
    DO_LOW : BOOL;
    AERATION_E_STOP_NC : BOOL;
END_VAR
VAR_OUTPUT
    BLOWER_RUN : BOOL;
    AERATION_BLOWER_CYCLE_COUNT : UINT;
END_VAR
VAR
    localDemand : BOOL;
    localDemandCounter : UINT;
    localPreviousBlowerRun : BOOL;
END_VAR
localDemand := DO_LOW AND AERATION_E_STOP_NC;
IF localDemand THEN
    IF localDemandCounter < UINT#500 THEN
        localDemandCounter := localDemandCounter + UINT#1;
    END_IF
ELSE
    localDemandCounter := UINT#0;
END_IF

BLOWER_RUN := (localDemandCounter = UINT#500);

IF BLOWER_RUN AND NOT localPreviousBlowerRun THEN
    IF AERATION_BLOWER_CYCLE_COUNT < UINT#65535 THEN
        AERATION_BLOWER_CYCLE_COUNT := AERATION_BLOWER_CYCLE_COUNT + UINT#1;
    END_IF
END_IF

localPreviousBlowerRun := BLOWER_RUN;
END_FUNCTION_BLOCK
