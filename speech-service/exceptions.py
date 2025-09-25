class SpeechServiceException(Exception):
    pass

class IncorrectRequestFormatError(SpeechServiceException):
    pass

class AuthorizationError(SpeechServiceException):
    pass

class TooBigFileError(SpeechServiceException):
    pass

class TooSmallFileError(SpeechServiceException):
    pass

class SberApiInternalError(SpeechServiceException):
    pass

