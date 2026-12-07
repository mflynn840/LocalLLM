namespace PineRidge.Core
{
    public interface IInteractable
    {
        string GetPromptText();
        bool CanInteract(UnityEngine.GameObject interactor);
        void Interact(UnityEngine.GameObject interactor);
    }

    public class SimpleInteractable : UnityEngine.MonoBehaviour, IInteractable
    {
        [UnityEngine.SerializeField] private string promptText = "Interact";

        public string GetPromptText() => promptText;
        public virtual bool CanInteract(UnityEngine.GameObject interactor) => true;
        public virtual void Interact(UnityEngine.GameObject interactor)
        {
            GameEvents.PublishNotify("Interacted: " + gameObject.name);
        }
    }
}