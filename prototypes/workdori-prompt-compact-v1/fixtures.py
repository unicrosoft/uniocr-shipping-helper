"""Only synthetic text, identical between the before/after screenshots."""
TITLE='변경 사항 확인'
ACTIONS=(('계속 편집','continue'),('저장하고 이동','save'))
SHORT='저장하지 않은 변경 사항이 있습니다.\n변경 내용을 저장하고 이동할까요?'
LONG=SHORT+'\n'+('저장할 폴더에 쓸 수 없습니다. 입력 내용은 유지됩니다. 폴더의 쓰기 가능 여부를 확인한 후 다시 시도해 주세요. '*5).strip()
