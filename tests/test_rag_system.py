from rag_system import RAGSystem, read_file


def test_files_in_different_folders_keep_distinct_names(tmp_path):
    rag = RAGSystem.__new__(RAGSystem)  # skip opening LanceDB; only the naming is under test
    rag.directory = str(tmp_path)
    assert rag.source_name(str(tmp_path / "week1" / "notes.md")) == "week1/notes.md"
    assert rag.source_name(str(tmp_path / "week2" / "notes.md")) == "week2/notes.md"


def test_slide_text_keeps_sentences_whole(tmp_path):
    pptx = __import__("pytest").importorskip("pptx")
    deck = pptx.Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[5])
    para = slide.shapes.title.text_frame.paragraphs[0]
    for text, bold in (("Gradient descent ", False), ("minimises", True), (" the loss.", False)):
        run = para.add_run()
        run.text, run.font.bold = text, bold
    path = tmp_path / "week3.pptx"
    deck.save(path)
    assert read_file(str(path)) == "Gradient descent minimises the loss."
