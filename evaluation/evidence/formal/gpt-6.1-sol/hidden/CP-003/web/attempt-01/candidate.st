FUNCTION_BLOCK FB_alarm_handling
VAR_INPUT
    Value : REAL;
    hiLevel : REAL;
    loLevel : REAL;
    hystWindow : REAL;
END_VAR
VAR_OUTPUT
    hiAlarm : BOOL := FALSE;
    loAlarm : BOOL := FALSE;
    error : BOOL := FALSE;
    status : WORD := WORD#16#0000;
END_VAR
VAR
    localValue : LREAL;
    localHigh : LREAL;
    localLow : LREAL;
    localWindow : LREAL;
END_VAR
IF loLevel >= hiLevel THEN
    error := TRUE;
    status := WORD#16#8001;
    RETURN;
END_IF;

localHigh := REAL_TO_LREAL(hiLevel);
localLow := REAL_TO_LREAL(loLevel);
localWindow := REAL_TO_LREAL(hystWindow);

IF F_AlarmHandlingSumSign(localWindow, localLow, -localHigh) >= INT#0 THEN
    error := TRUE;
    status := WORD#16#8002;
    RETURN;
END_IF;

error := FALSE;
status := WORD#16#0000;
localValue := REAL_TO_LREAL(Value);

IF Value > hiLevel THEN
    hiAlarm := TRUE;
ELSIF F_AlarmHandlingSumSign(localHigh, -localWindow, -localValue) > INT#0 THEN
    hiAlarm := FALSE;
END_IF;

IF Value < loLevel THEN
    loAlarm := TRUE;
ELSIF F_AlarmHandlingSumSign(localValue, -localLow, -localWindow) > INT#0 THEN
    loAlarm := FALSE;
END_IF;
END_FUNCTION_BLOCK

FUNCTION F_AlarmHandlingSumSign : INT
VAR_INPUT
    termA : LREAL;
    termB : LREAL;
    termC : LREAL;
END_VAR
VAR
    localLowerPair : LREAL;
    localUpperPair : LREAL;
    localLowest : LREAL;
    localMiddle : LREAL;
    localHighest : LREAL;
    localLoneMagnitude : LREAL;
    localLoneSign : INT;
    localLargerMagnitude : LREAL;
    localSmallerMagnitude : LREAL;
    localGap : LREAL;
END_VAR
(* Sort the terms to identify the lone sign in a mixed sum. *)
localLowerPair := MIN(termA, termB);
localUpperPair := MAX(termA, termB);
localLowest := MIN(localLowerPair, termC);
localMiddle := LIMIT(localLowerPair, termC, localUpperPair);
localHighest := MAX(localUpperPair, termC);

IF localLowest >= LREAL#0.0 THEN
    F_AlarmHandlingSumSign := BOOL_TO_INT(localHighest > LREAL#0.0);
    RETURN;
ELSIF localHighest <= LREAL#0.0 THEN
    F_AlarmHandlingSumSign := -INT#1;
    RETURN;
END_IF;

IF localMiddle >= LREAL#0.0 THEN
    localLoneMagnitude := -localLowest;
    localLoneSign := -INT#1;
    localLargerMagnitude := localHighest;
    localSmallerMagnitude := localMiddle;
ELSE
    localLoneMagnitude := localHighest;
    localLoneSign := INT#1;
    localLargerMagnitude := -localLowest;
    localSmallerMagnitude := -localMiddle;
END_IF;

IF localLoneMagnitude < localLargerMagnitude THEN
    F_AlarmHandlingSumSign := -localLoneSign;
ELSIF localLoneMagnitude > LREAL#2.0 * localLargerMagnitude THEN
    F_AlarmHandlingSumSign := localLoneSign;
ELSE
    (* The magnitudes are within a factor of two, so the subtraction is exact. *)
    localGap := localLoneMagnitude - localLargerMagnitude;
    IF localGap < localSmallerMagnitude THEN
        F_AlarmHandlingSumSign := -localLoneSign;
    ELSIF localGap > localSmallerMagnitude THEN
        F_AlarmHandlingSumSign := localLoneSign;
    ELSE
        F_AlarmHandlingSumSign := INT#0;
    END_IF;
END_IF;
END_FUNCTION
